import { auth } from "./loja-firebase-config.js";
import { onAuthStateChanged } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";

const API = `${window.AGROGENIUS_API_BASE}/api/market`;
let usuario = null;
window.anunciosDaRegiao = { cariri: { compradores: [], vendedores: [] }, tiangua: { compradores: [], vendedores: [] } };

async function request(path, options = {}) {
  if (!usuario) throw new Error("Faça login para usar o mercado.");
  const token = await usuario.getIdToken();
  const response = await fetch(`${API}${path}`, { ...options, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.erro || "Não foi possível concluir a operação.");
  return body;
}

function esc(value) { return String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" })[c]); }
function brl(value) { return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }

function renderMine(listings) {
  const tbody = document.getElementById("meus-anuncios");
  tbody.innerHTML = listings.length ? listings.map(item => `<tr data-anuncio-id="${item.id}" data-cidade="${esc(item.cidade)}" data-tipo="${item.tipo}" data-observacoes="${esc(item.observacoes)}"><td>${item.tipo === "venda" ? "🌱" : "🛒"} ${esc(item.produto)}</td><td>${item.quantidade}kg</td><td>${brl(item.preco)}</td><td><span class="${item.status === "ativo" ? "status-ativo" : "status-inativo"}">${item.status === "ativo" ? "Ativo" : "Pausado"}</span></td><td><div class="anuncio-acoes"><button class="acao-anuncio" onclick="alternarStatusAnuncio(this)">${item.status === "ativo" ? "Pausar" : "Ativar"}</button><button class="acao-anuncio" onclick="editarAnuncio(this)">Editar</button><button class="acao-anuncio acao-excluir" onclick="excluirAnuncio(this)">Excluir</button></div></td></tr>`).join("") : '<tr><td colspan="5" style="text-align:center;color:var(--gray-400)">Nenhum anúncio ainda. Publique sua produção ou uma intenção de compra.</td></tr>';
}

function regionMatches(city, region) {
  const text = String(city || "").toLocaleLowerCase("pt-BR");
  const cities = region === "tiangua" ? ["tianguá", "tiangua", "ubajara", "viçosa", "vicosa"] : ["juazeiro", "crato", "barbalha", "missão velha", "missao velha"];
  return cities.some(cityName => text.includes(cityName));
}

async function loadMine() { renderMine(await request("/listings?mine=1")); }
async function loadNearby() {
  const listings = await request("/listings");
  window.anunciosDaRegiao = { cariri: { compradores: [], vendedores: [] }, tiangua: { compradores: [], vendedores: [] } };
  for (const item of listings) for (const region of Object.keys(window.anunciosDaRegiao)) if (regionMatches(item.cidade, region)) window.anunciosDaRegiao[region][item.tipo === "compra" ? "compradores" : "vendedores"].push({ nome: item.vendedor_nome || "Agricultor AgroGenius", local: item.cidade, produto: item.produto, distancia: "Na sua região", telefone: item.contato_publico ? item.vendedor_telefone : "" });
  window.dispatchEvent(new Event("anuncios-regiao-atualizados"));
}

window.salvarAnuncioFirebase = async data => { const id = data.id; delete data.id; await request(id ? `/listings/${id}` : "/listings", { method: id ? "PUT" : "POST", body: JSON.stringify(data) }); await Promise.all([loadMine(), loadNearby()]); };
window.atualizarStatusAnuncioFirebase = async (id, status) => { await request(`/listings/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }); await Promise.all([loadMine(), loadNearby()]); };
window.excluirAnuncioFirebase = async id => { await request(`/listings/${id}`, { method: "DELETE" }); await Promise.all([loadMine(), loadNearby()]); };

onAuthStateChanged(auth, async currentUser => {
  usuario = currentUser;
  if (!usuario) {
    document.getElementById("meus-anuncios").innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--gray-400)">Entre na sua conta para publicar e gerenciar anúncios.</td></tr>';
    window.dispatchEvent(new Event("anuncios-regiao-atualizados"));
    return;
  }
  try { await Promise.all([loadMine(), loadNearby()]); } catch (error) { console.error(error); document.getElementById("meus-anuncios").innerHTML = `<tr><td colspan="5" style="text-align:center;color:#ff9292">${esc(error.message)}</td></tr>`; }
});
