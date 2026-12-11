/**
 * Compra Inteligente — robô instantâneo do Instagram (Cloudflare Worker, plano grátis)
 *
 * 1) "Comente QUERO": responde o comentário e manda o link da oferta no direct.
 * 2) Busca de ofertas: no post de busca, a pessoa comenta o que procura
 *    (ex.: "mixer walita 800w") e recebe no direct as melhores ofertas da Shopee
 *    com o link de afiliado.
 *
 * Recebe os comentários na hora pelo webhook da Meta e, por segurança,
 * confere os posts recentes a cada 10 minutos (Cron Trigger).
 *
 * Segredos (Settings → Variables and Secrets): IG_TOKEN, IG_USER_ID,
 *   SHOPEE_APP_ID, SHOPEE_SECRET, VERIFY_TOKEN
 * KV namespace ligado como: RESP
 */

const GRAPH = "https://graph.facebook.com/v22.0";
const SHOPEE = "https://open-api.affiliate.shopee.com.br/graphql";
const DADOS = "https://raw.githubusercontent.com/comprainteligentepromo/ofertas/main/docs/ofertas.json";
const VITRINE = "https://comprainteligentepromo.github.io/ofertas/";
const QUERO = /\b(quero|link|manda|valor|pre[çc]o)\b/i;
const FIM_NATAL = "2026-12-20";
const emAndamento = new Set();
const CRON_BOT = "7 * * * *";   // de hora em hora: acorda o bot de postagens no GitHub
const REPO = "comprainteligentepromo/ofertas";

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    // Verificação do webhook pela Meta
    if (req.method === "GET" && url.pathname === "/diagnostico") {
      // Mostra só contagens e mensagens de erro (sem produtos e sem chaves)
      const termo = (url.searchParams.get("q") || "fone bluetooth").slice(0, 60);
      const info = { termo, variacoes: variacoesBusca(termo), chaves: {
        SHOPEE_APP_ID: !!env.SHOPEE_APP_ID, SHOPEE_SECRET: !!env.SHOPEE_SECRET,
        tam_app_id: (env.SHOPEE_APP_ID || "").trim().length, tam_secret: (env.SHOPEE_SECRET || "").trim().length } , tentativas: [] };
      for (const t of info.variacoes) {
        try {
          const r = await consultar(env, t);
          info.tentativas.push({ t, formato: r.formato, resultados: r.nodes.length, escolhidos: escolherMelhores(termo, r.nodes).length });
        } catch (e) { info.tentativas.push({ t, erro: String(e.message).slice(0, 400) }); }
      }
      return new Response(JSON.stringify(info, null, 1), { headers: { "Content-Type": "application/json; charset=utf-8" } });
    }
    if (req.method === "GET") {
      if (url.searchParams.get("hub.verify_token") === env.VERIFY_TOKEN) {
        return new Response(url.searchParams.get("hub.challenge") || "", { status: 200 });
      }
      return new Response("Compra Inteligente: robô no ar ✅", { status: 200 });
    }
    if (req.method === "POST") {
      let corpo = {};
      try { corpo = await req.json(); } catch (_) { /* ignora */ }
      ctx.waitUntil(processarWebhook(corpo, env).catch(e => console.log("erro webhook", e.message)));
      return new Response("ok", { status: 200 });
    }
    return new Response("método não suportado", { status: 405 });
  },

  async scheduled(evt, env, ctx) {
    if (evt.cron === CRON_BOT) {
      ctx.waitUntil(acordarBot(env).catch(e => console.log("erro ao acordar o bot", e.message)));
      return;
    }
    ctx.waitUntil(varrerPostsRecentes(env).catch(e => console.log("erro varredura", e.message)));
  },
};

// ---------------------------------------------------------------- relógio do bot
/** Dispara o "Postar ofertas" no GitHub na hora certa (o agendamento do GitHub atrasa/pula). */
async function acordarBot(env) {
  if (!env.GH_TOKEN) { console.log("GH_TOKEN não configurado"); return; }
  const hora = Number(new Date().toLocaleString("en-US", { timeZone: "America/Sao_Paulo", hour: "numeric", hour12: false }));
  if (hora < 8 || hora > 22) return;
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/postar.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN.trim()}`, Accept: "application/vnd.github+json",
               "User-Agent": "comprainteligente-robo", "X-GitHub-Api-Version": "2022-11-28" },
    body: JSON.stringify({ ref: "main", inputs: { acao: "normal", origem: "cloudflare" } }),
  });
  console.log("acordar bot:", r.status);
}

// ---------------------------------------------------------------- entrada
async function processarWebhook(corpo, env) {
  const dados = await carregarDados();
  for (const entry of corpo.entry || []) {
    for (const ch of entry.changes || []) {
      if (ch.field !== "comments" || !ch.value) continue;
      const v = ch.value;
      if (v.from && String(v.from.id) === String(env.IG_USER_ID)) continue; // comentário nosso
      await tratarComentario({ id: v.id, text: v.text || "", mediaId: v.media && v.media.id }, env, dados);
    }
  }
}

async function varrerPostsRecentes(env) {
  const dados = await carregarDados();
  const posts = (await api(env, "GET", `${env.IG_USER_ID}/media`, { fields: "id,timestamp", limit: 6 })).data || [];
  const ids = new Set(posts.map(p => p.id));
  if (dados.busca_post_id) ids.add(dados.busca_post_id);
  for (const mediaId of ids) {
    let comentarios = [];
    try {
      comentarios = (await api(env, "GET", `${mediaId}/comments`, { fields: "id,text,from", limit: 30 })).data || [];
    } catch (e) { console.log("comentários", mediaId, e.message); continue; }
    for (const c of comentarios) {
      if (c.from && String(c.from.id) === String(env.IG_USER_ID)) continue;
      await tratarComentario({ id: c.id, text: c.text || "", mediaId }, env, dados);
    }
  }
}

// ---------------------------------------------------------------- lógica
async function tratarComentario(c, env, dados) {
  if (!c.id || (await env.RESP.get(c.id)) || emAndamento.has(c.id)) return;   // já respondido
  emAndamento.add(c.id);
  const ehBusca = dados.busca_post_id && c.mediaId === dados.busca_post_id;
  let direct, publico;

  if (ehBusca) {
    const termo = limparBusca(c.text);
    if (termo.length >= 3) {
      let achados = null;
      try { achados = await buscarShopee(termo, env); } catch (e) { console.log("busca falhou", e.message); }
      if (achados === null) {
        // erro do nosso lado ou da Shopee: não marca como respondido, tenta de novo na próxima verificação
        emAndamento.delete(c.id);
        return;
      }
      direct = textoBusca(termo, achados);
      publico = achados.length ? "Te mandei as melhores opções no direct! 📩"
                               : "Não achei esse produto agora 😕 Tenta descrever de outro jeito?";
    } else {
      direct = `Oi! 😊 Me diz o produto que você procura com um pouco mais de detalhe (ex.: "mixer walita 800w") que eu busco as melhores ofertas pra você.`;
      publico = "Me conta o produto com mais detalhes que eu busco pra você 😉";
    }
  } else if (QUERO.test(c.text)) {
    const ofertas = (dados.ofertas || []).filter(o => o.ig_id === c.mediaId);
    direct = textoQuero(ofertas);
    publico = "Te mandei o link no direct! 📩";
  } else {
    emAndamento.delete(c.id);
    return; // comentário comum: não responde
  }

  // marca antes de enviar, para nunca responder duas vezes
  await env.RESP.put(c.id, "1", { expirationTtl: 60 * 60 * 24 * 10 });
  emAndamento.delete(c.id);
  let enviou = false;
  try {
    await api(env, "POST", `${env.IG_USER_ID}/messages`, null,
      { recipient: { comment_id: c.id }, message: { text: direct.slice(0, 990) } });
    enviou = true;
  } catch (e) { console.log("direct falhou", e.message); }
  try {
    await api(env, "POST", `${c.id}/replies`, { message: enviou ? publico : `Tá no link da bio! ${VITRINE}` });
  } catch (e) { console.log("resposta pública falhou", e.message); }
}

function limparBusca(t) {
  return t.replace(/@\w[\w.]*/g, " ")
          .replace(/[^\p{L}\p{N}\s\-+.,"]/gu, " ")
          .replace(/\b(eu\s+)?quero\b|\bprocuro\b|\bbusca(r)?\b|\bpor favor\b|\bpfv?\b|\b(me\s+)?manda\b|\blink\b|\bvalor\b|\bpre[çc]o\b|\btem\b|\balgu[eé]m\b/gi, " ")
          .replace(/^\s*((o|a|os|as|um|uma|do|da|dos|das|de|pra|para|olha|isso|esse|essa)\s+)+/i, " ")
          .replace(/\s+/g, " ").trim().slice(0, 80);
}

function curto(t, n = 70) {
  t = (t || "").trim();
  if (t.length <= n) return t;
  return t.slice(0, n).replace(/\s+\S*$/, "").replace(/[\s|\-·,]+$/, "") + "…";
}

function brl(v) {
  return Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function agoraBR() {
  return new Date().toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function textoQuero(ofertas) {
  if (!ofertas.length) {
    return `Oi! 😊 Todas as nossas ofertas estão aqui, numeradas: ${VITRINE}\nLinks de afiliado. Preço e estoque podem mudar.`;
  }
  const l = ["Oi! 😊 Aqui está o link que você pediu:"];
  for (const o of ofertas.slice(0, 5)) l.push(`\n#${o.numero} · ${curto(o.titulo)}\n${o.link}`);
  l.push(`\n${ofertas.length === 1 ? "Link" : "Links"} de afiliado. Preço e estoque podem mudar.`);
  return l.join("\n");
}

function textoBusca(termo, achados) {
  if (!achados.length) {
    return `Busquei "${termo}" na Shopee e não encontrei esse produto agora 😕\n` +
           `Tente descrever de outro jeito (tipo de produto + marca) ou veja as ofertas do dia: ${VITRINE}`;
  }
  const temPromo = achados.some(o => o.desconto >= 15);
  const l = [temPromo
    ? `🔎 Busquei "${termo}" na Shopee. As melhores ofertas agora:`
    : `🔎 Busquei "${termo}" na Shopee. Não encontrei promoções fortes pra esse produto agora, mas estas são as opções com melhor custo-benefício (bem avaliadas e com bom preço):`];
  achados.forEach((o, i) => {
    const desc = o.desconto ? ` (-${o.desconto}%)` : "";
    const nota = o.nota ? ` · ⭐ ${o.nota.toFixed(1).replace(".", ",")}` : "";
    const vendas = o.vendas >= 50 ? ` · ${o.vendas}+ vendidos` : "";
    l.push(`\n${i + 1}) ${curto(o.titulo, 65)}\n${brl(o.preco)}${desc}${nota}${vendas}\n${o.link}`);
  });
  if (!temPromo) l.push("\nVale salvar e conferir de novo nos próximos dias: o preço pode baixar.");
  l.push(`\nPreços de ${agoraBR()}: confira na loja antes de comprar.`);
  if (new Date().toISOString().slice(0, 10) <= FIM_NATAL) l.push("📦 Confira o prazo de entrega pro seu CEP.");
  l.push("Links de afiliado.");
  return l.join("\n");
}

// ---------------------------------------------------------------- Shopee
async function sha256hex(txt) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(txt));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
}

async function shopee(env, query, variables) {
  let ultimoErro;
  for (let i = 0; i < 2; i++) {          // a Shopee às vezes devolve "System Error" momentâneo
    try { return await shopeeUmaVez(env, query, variables); }
    catch (e) { ultimoErro = e; await new Promise(r => setTimeout(r, 400)); }
  }
  throw ultimoErro;
}

async function shopeeUmaVez(env, query, variables) {
  const corpo = JSON.stringify(variables ? { query, variables } : { query });
  const ts = Math.floor(Date.now() / 1000).toString();
  const appId = env.SHOPEE_APP_ID.trim();
  const sig = await sha256hex(appId + ts + corpo + env.SHOPEE_SECRET.trim());
  const r = await fetch(SHOPEE, {
    method: "POST",
    headers: { "Content-Type": "application/json",
               Authorization: `SHA256 Credential=${appId}, Timestamp=${ts}, Signature=${sig}` },
    body: corpo,
  });
  const j = await r.json();
  if (j.errors) throw new Error(JSON.stringify(j.errors).slice(0, 200));
  return j.data;
}

/** Variações da busca: a frase original e versões mais simples (medidas reescritas, sem números). */
export function variacoesBusca(termo) {
  const v = [termo];
  const medida = termo.replace(/(\d+)[,.](\d+)\s*m\b/gi, (_, a, b) => `${a}${b.padEnd(2, "0")}cm`);
  if (medida !== termo) v.push(medida);
  const ponto = termo.replace(/(\d+),(\d+)/g, "$1.$2");
  if (ponto !== termo) v.push(ponto);
  const semNumeros = termo.replace(/\S*\d\S*/g, " ").replace(/\s+/g, " ").trim();
  if (semNumeros && semNumeros !== termo && semNumeros.length >= 3) v.push(semNumeros);
  const palavras = semNumeros.split(" ").filter(p => p.length > 2);
  if (palavras.length > 2) v.push(palavras.slice(0, 2).join(" "));
  return [...new Set(v)];
}

const CAMPOS = "itemId productName priceMin priceDiscountRate commissionRate ratingStar sales shopName imageUrl offerLink productLink";
const FORMATOS = [
  ["A-variaveis-vendas", `query Busca($keyword: String, $page: Int, $limit: Int) { productOfferV2(keyword: $keyword, sortType: 2, page: $page, limit: $limit) { nodes { ${CAMPOS} } } }`, true],
  ["B-variaveis", `query Busca($keyword: String, $page: Int, $limit: Int) { productOfferV2(keyword: $keyword, page: $page, limit: $limit) { nodes { ${CAMPOS} } } }`, true],
  ["C-inline", null, false],
];

async function consultar(env, termo) {
  const erros = [];
  for (const [nome, q, usaVars] of FORMATOS) {
    try {
      const query = q || `{ productOfferV2(keyword: ${JSON.stringify(termo)}, limit: 20) { nodes { itemId productName priceMin offerLink } } }`;
      const d = await shopee(env, query, usaVars ? { keyword: termo, page: 1, limit: 30 } : undefined);
      return { nodes: d.productOfferV2.nodes || [], formato: nome };
    } catch (e) { erros.push(`${nome}: ${String(e.message).slice(0, 120)}`); }
  }
  throw new Error(erros.join(" | "));
}

async function buscarShopee(termo, env) {
  const vistos = new Map();
  let algumaRespondeu = false;
  for (const t of variacoesBusca(termo)) {
    let nodes = [];
    try { nodes = (await consultar(env, t)).nodes; algumaRespondeu = true; }
    catch (e) { console.log("shopee", t, e.message); }
    for (const n of nodes) if (!vistos.has(n.itemId)) vistos.set(n.itemId, n);
    if (escolherMelhores(termo, [...vistos.values()]).length >= 3) break;
  }
  if (!algumaRespondeu) throw new Error("Shopee indisponível");
  const melhores = escolherMelhores(termo, [...vistos.values()]);
  // marca os links com a origem "busca" (aparece no painel de afiliados da Shopee)
  for (const o of melhores) o.link = await linkComOrigem(env, o, "busca");
  return melhores;
}

async function linkComOrigem(env, o, origem) {
  if (!o.linkProduto) return o.link;
  try {
    const q = `mutation { generateShortLink(input: {originUrl: ${JSON.stringify(o.linkProduto)}, subIds: [${JSON.stringify(origem)}]}) { shortLink } }`;
    return (await shopeeUmaVez(env, q)).generateShortLink.shortLink || o.link;
  } catch (e) { console.log("subId", e.message); return o.link; }
}

function normalizar(t) {
  return (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

/** Escolhe até 3 opções: relevantes para o pedido; prefere bem avaliadas e com desconto,
 *  mas, se não houver, entrega o melhor custo-benefício que encontrou. */
export function escolherMelhores(termo, nodes) {
  const todas = normalizar(termo).split(/\s+/).filter(p => p.length > 1);
  const palavras = todas.filter(p => /[a-z]/.test(p) && !/\d/.test(p));     // "buffet"
  const numeros = todas.filter(p => /\d/.test(p)).map(p => p.replace(/\D/g, "")); // "140"
  const pontuadas = nodes.map(n => {
    const nome = normalizar(n.productName);
    const nomeDigitos = nome.replace(/[^\d]/g, " ");
    const casam = palavras.filter(p => nome.includes(p)).length;
    const rel = palavras.length ? casam / palavras.length : 1;
    const bonusNum = numeros.filter(x => x && nomeDigitos.split(/\s+/).includes(x)).length;
    const nota = Number(n.ratingStar || 0), vendas = Number(n.sales || 0);
    const desconto = Math.round(Number(n.priceDiscountRate || 0));
    const score = rel * 10 + bonusNum * 2 + desconto / 15 + Math.log10(vendas + 1) + (nota >= 4.7 ? 1 : 0);
    return { titulo: n.productName, preco: Number(n.priceMin), desconto, nota, vendas, link: n.offerLink,
             linkProduto: n.productLink, rel, score };
  }).filter(o => o.link && o.preco > 0);
  const ordenar = l => l.sort((a, b) => b.score - a.score).slice(0, 3);
  // do mais exigente ao mais flexível
  const niveis = [
    o => o.rel >= 0.5 && (o.nota === 0 || o.nota >= 4.3),
    o => o.rel >= 0.5,
    o => o.rel > 0,
  ];
  for (const f of niveis) {
    const r = ordenar(pontuadas.filter(f));
    if (r.length) return r;
  }
  return [];
}

// ---------------------------------------------------------------- utilidades
async function carregarDados() {
  try {
    const r = await fetch(`${DADOS}?t=${Date.now()}`, { cf: { cacheTtl: 30 } });
    return await r.json();
  } catch (_) { return { ofertas: [] }; }
}

async function api(env, metodo, caminho, params, json) {
  const u = new URL(`${GRAPH}/${caminho}`);
  for (const [k, v] of Object.entries(params || {})) u.searchParams.set(k, v);
  u.searchParams.set("access_token", env.IG_TOKEN.trim());
  const r = await fetch(u, metodo === "GET" ? {} : {
    method: "POST",
    headers: json ? { "Content-Type": "application/json" } : {},
    body: json ? JSON.stringify(json) : undefined,
  });
  const j = await r.json();
  if (!r.ok) throw new Error(`${caminho}: ${JSON.stringify(j).slice(0, 300)}`);
  return j;
}

export const _teste = { limparBusca, textoBusca, textoQuero, tratarComentario, variacoesBusca };
