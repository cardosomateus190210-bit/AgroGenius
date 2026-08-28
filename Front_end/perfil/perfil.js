import { auth, db } from "../firebase-config.js";

import { onAuthStateChanged, signOut } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";

import {
  doc,
  getDoc,
  setDoc,
  collection,
  addDoc,
  serverTimestamp
} from "https://www.gstatic.com/firebasejs/10.12.5/firebase-firestore.js";

const saveButton = document.querySelector("#saveProfile");

const profileName = document.querySelector("#profileName");
const profileNome = document.querySelector("#profileNome");
const profileEmail = document.querySelector("#profileEmail");
const profileTelefone = document.querySelector("#profileTelefone");
const profileCidade = document.querySelector("#profileCidade");
const profileBio = document.querySelector("#profileBio");
const contatoPublico = document.querySelector("#contatoPublico");
const openMarketMap = document.querySelector("#openMarketMap");

const farmsGrid = document.getElementById("farmsGrid");
const saveFarm = document.getElementById("saveFarm");
const deleteProfile = document.getElementById("deleteProfile");

let usuarioAtual = null;

async function sincronizarPerfilMercado(perfil) {
  const token = await usuarioAtual.getIdToken();
  const registro = await fetch(`${window.AGROGENIUS_API_BASE}/api/auth/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
    body: JSON.stringify({ nome: perfil.nome, telefone: perfil.telefone })
  });
  if (!registro.ok) throw new Error((await registro.json()).erro || "Não foi possível registrar o usuário no MySQL.");
  const resposta = await fetch(`${window.AGROGENIUS_API_BASE}/api/market/profile`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
    body: JSON.stringify(perfil)
  });
  if (!resposta.ok) throw new Error((await resposta.json()).erro || "Não foi possível sincronizar o perfil de mercado.");
}

async function apiMercado(caminho, opcoes = {}) {
  const token = await usuarioAtual.getIdToken();
  const resposta = await fetch(`${window.AGROGENIUS_API_BASE}/api/market${caminho}`, {
    ...opcoes,
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}`, ...(opcoes.headers || {}) }
  });
  if (resposta.status === 204) return null;
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.erro || "Não foi possível concluir a operação.");
  return dados;
}

function textoSeguro(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, caractere => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" })[caractere]);
}

async function carregarFazendas() {
  const fazendas = await apiMercado("/farms");
  farmsGrid.innerHTML = fazendas.length ? fazendas.map(fazenda => `
    <div class="farm-card" data-fazenda-id="${fazenda.id}">
      <div class="farm-top"><div class="farm-status"></div><span>Monitoramento ativo</span></div>
      <h3>${textoSeguro(fazenda.nome)}</h3>
      <div class="farm-info"><p>📍 ${textoSeguro(fazenda.localizacao)}</p><p>🌱 ${textoSeguro(fazenda.cultivo)}</p><p>📏 ${textoSeguro(fazenda.tamanho)}</p></div>
      <button class="farm-btn delete-farm" type="button">Excluir fazenda</button>
    </div>`).join("") : '<p style="color:#999">Nenhuma fazenda cadastrada ainda.</p>';
}

onAuthStateChanged(auth, async (usuario) => {
  if (!usuario) {
    alert("Você precisa estar logado para acessar o perfil.");
    window.location.href = "../loginPage/login.html";
    return;
  }

  usuarioAtual = usuario;

  try {
    const refUsuario = doc(db, "usuarios", usuario.uid);
    const documento = await getDoc(refUsuario);

    if (documento.exists()) {
      const perfil = documento.data();

      profileName.innerText = perfil.nome || "Usuário";
      profileNome.value = perfil.nome || "";
      profileEmail.value = perfil.email || usuario.email || "";
      profileTelefone.value = perfil.telefone || "";

      if (perfil.cidade && perfil.estado) {
        profileCidade.value = `${perfil.cidade} - ${perfil.estado}`;
      } else {
      profileCidade.value = perfil.cidade || "";
      }
      profileBio.value = perfil.bio || "";
      contatoPublico.checked = Boolean(perfil.contato_publico);

    } else {
      await setDoc(refUsuario, {
        nome: "",
        email: usuario.email || "",
        telefone: "",
        cidade: "",
        estado: "",
        criadoEm: serverTimestamp()
      });

      profileName.innerText = "Usuário";
      profileNome.value = "";
      profileEmail.value = usuario.email || "";
      profileTelefone.value = "";
      profileCidade.value = "";
    }

    await carregarFazendas();

  } catch (erro) {
    console.error("Erro ao carregar perfil:", erro);
    alert("Erro ao carregar dados do perfil: " + erro.message);
  }
});

saveButton.addEventListener("click", async () => {
  if (!usuarioAtual) {
    alert("Usuário ainda não carregou.");
    return;
  }

  const cidadeEstado = profileCidade.value.trim();

  if (cidadeEstado === "") {
    alert("Preencha a cidade e o estado. Exemplo: Tianguá - CE");
    return;
  }

  let cidade = cidadeEstado;
  let estado = "";

  if (cidadeEstado.includes("-")) {
    const partes = cidadeEstado.split("-");
    cidade = partes[0].trim();
    estado = partes[1].trim().toUpperCase();
  }

  if (cidade === "" || estado === "") {
    alert("Digite nesse formato: Tianguá - CE");
    return;
  }

  try {
    const refUsuario = doc(db, "usuarios", usuarioAtual.uid);

    await setDoc(refUsuario, {
      nome: profileNome.value.trim(),
      email: profileEmail.value.trim(),
      telefone: profileTelefone.value.trim(),
      cidade: cidade,
      estado: estado,
      atualizadoEm: serverTimestamp()
    }, { merge: true });

    await sincronizarPerfilMercado({
      nome: profileNome.value.trim(), telefone: profileTelefone.value.trim(), cidade, estado,
      bio: profileBio.value.trim(), contato_publico: contatoPublico.checked
    });

    profileName.innerText = profileNome.value || "Usuário";

    saveButton.innerText = "Salvo!";

    setTimeout(() => {
      saveButton.innerText = "Salvar";
    }, 2000);

  } catch (erro) {
    console.error("Erro ao salvar perfil:", erro);
    alert("Erro ao salvar perfil: " + erro.message);
  }
});

if (openMarketMap) {
  openMarketMap.addEventListener("click", () => {
    const cidade = profileCidade.value.trim();
    if (!cidade) return alert("Informe sua cidade antes de abrir o mapa.");
    window.open(`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(cidade)}`, "_blank", "noopener");
  });
}

if (saveFarm) saveFarm.addEventListener("click", async () => {
  const nome = document.getElementById("farmName").value.trim();
  const localizacao = document.getElementById("farmLocation").value.trim();
  const tamanho = document.getElementById("farmSize").value.trim();
  const cultivo = document.getElementById("farmCrop").value.trim();
  if (!nome || !localizacao || !tamanho || !cultivo) return alert("Preencha todos os campos da fazenda.");
  try {
    await apiMercado("/farms", { method: "POST", body: JSON.stringify({ nome, localizacao, tamanho, cultivo }) });
    ["farmName", "farmLocation", "farmSize", "farmCrop"].forEach(id => document.getElementById(id).value = "");
    await carregarFazendas();
  } catch (erro) { alert("Erro ao cadastrar fazenda: " + erro.message); }
});

farmsGrid.addEventListener("click", async evento => {
  const botao = evento.target.closest(".delete-farm");
  if (!botao || !confirm("Excluir esta fazenda?")) return;
  try { await apiMercado(`/farms/${botao.closest(".farm-card").dataset.fazendaId}`, { method: "DELETE" }); await carregarFazendas(); }
  catch (erro) { alert("Erro ao excluir fazenda: " + erro.message); }
});

deleteProfile?.addEventListener("click", async () => {
  if (!confirm("Excluir definitivamente sua conta, perfil, fazendas e anúncios? Esta ação não pode ser desfeita.")) return;
  try { await apiMercado("/profile", { method: "DELETE" }); await signOut(auth); window.location.href = "../landing_page/index.html"; }
  catch (erro) { alert("Erro ao excluir conta: " + erro.message); }
});
