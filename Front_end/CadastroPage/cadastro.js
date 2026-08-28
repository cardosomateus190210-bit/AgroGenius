console.log("cadastro.js carregou");
import { auth, db } from "../firebase-config.js";

import { createUserWithEmailAndPassword, deleteUser, updateProfile } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";

import { doc, setDoc, serverTimestamp } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-firestore.js";

const form = document.querySelector(".register-form");
const API_URL = `${window.AGROGENIUS_API_BASE}/api/auth`;

async function verificarDisponibilidade(nome, email) {
  const resposta = await fetch(`${API_URL}/availability`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nome, email })
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.erro || "Não foi possível validar o cadastro.");
  if (!dados.disponivel) throw new Error("Nome ou e-mail já está cadastrado.");
}

async function sincronizarNoMySQL(usuario, nome, telefone) {
  const token = await usuario.getIdToken();
  const resposta = await fetch(`${API_URL}/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
    body: JSON.stringify({ nome, telefone })
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.erro || "Não foi possível salvar o cadastro no banco.");
}

function formatarTelefone(numero) {
  let telefone = numero.replace(/\D/g, "");

  if (!telefone.startsWith("55")) {
    telefone = "55" + telefone;
  }

  return "+" + telefone;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();

  const nome = document.querySelector("#nome").value;
  const email = document.querySelector("#email").value;
  const telefoneDigitado = document.querySelector("#telefone").value;
  const senha = document.querySelector("#senha").value;
  const confirmarSenha = document.querySelector("#confirmar-senha").value;

  if (senha !== confirmarSenha) {
    alert("As senhas não são iguais.");
    return;
  }

  const telefone = formatarTelefone(telefoneDigitado);
  let usuario = null;

  try {
    await verificarDisponibilidade(nome.trim(), email.trim().toLowerCase());
    const contaCriada = await createUserWithEmailAndPassword(auth, email, senha);

    usuario = contaCriada.user;

    await updateProfile(usuario, {
      displayName: nome
    });

    await sincronizarNoMySQL(usuario, nome.trim(), telefone);

    await setDoc(doc(db, "usuarios", usuario.uid), {
      uid: usuario.uid,
      nome: nome,
      email: email,
      telefone: telefone,
      alertas: {
        sms: true,
        seca: true,
        chuva: true,
        calor: true
      },
      criadoEm: serverTimestamp()
    });

    alert("Conta criada com sucesso!");

    window.location.href = "../loginPage/login.html";

  } catch (erro) {
    console.error("Erro ao criar conta:", erro);

    if (usuario) {
      try {
        await deleteUser(usuario);
      } catch (erroRemocao) {
        console.error("Erro ao reverter a conta Firebase:", erroRemocao);
      }
    }

    if (erro.code === "auth/email-already-in-use") {
      alert("Esse e-mail já está cadastrado.");
    } else if (erro.code === "auth/weak-password") {
      alert("A senha precisa ter pelo menos 6 caracteres.");
    } else if (erro.code === "auth/invalid-email") {
      alert("E-mail inválido.");
    } else if (erro.message) {
      alert(erro.message);
    } else {
      alert("Erro ao criar conta. Veja o console.");
    }
  }
});
