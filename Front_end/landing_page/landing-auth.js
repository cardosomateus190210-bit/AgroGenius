import { auth } from "../firebase-config.js";
import { onAuthStateChanged, signOut } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";

const signup = document.getElementById("nav-signup");
const logout = document.getElementById("nav-logout");
const heroCta = document.getElementById("hero-cta");

onAuthStateChanged(auth, user => {
  const loggedIn = Boolean(user);
  signup.hidden = loggedIn;
  logout.hidden = !loggedIn;
  if (heroCta) {
    heroCta.href = loggedIn
      ? "/Front_end/Loja_page/loja.html"
      : "/Front_end/CadastroPage/cadastro.html";
    heroCta.querySelector("span").textContent = loggedIn
      ? "Acessar loja"
      : "Criar conta";
  }
});

logout.addEventListener("click", async () => {
  await signOut(auth);
  window.location.href = "/Front_end/landing_page/index.html";
});
