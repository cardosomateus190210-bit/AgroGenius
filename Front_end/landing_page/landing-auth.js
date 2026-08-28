import { auth } from "../firebase-config.js";
import { onAuthStateChanged, signOut } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";

const signup = document.getElementById("nav-signup");
const logout = document.getElementById("nav-logout");
const profile = document.getElementById("nav-login");
const heroCta = document.getElementById("hero-cta");

onAuthStateChanged(auth, user => {
  const loggedIn = Boolean(user);
  signup.hidden = loggedIn;
  logout.hidden = !loggedIn;
  profile.textContent = loggedIn ? (user.displayName || "Meu perfil") : "Entrar";
  profile.href = loggedIn ? "/Front_end/perfil/perfil.html" : "/Front_end/loginPage/login.html";
  if (loggedIn && heroCta) {
    heroCta.href = "/Front_end/Loja_page/loja.html";
    heroCta.querySelector("span").textContent = "Acessar mercado";
  }
});

logout.addEventListener("click", async () => {
  await signOut(auth);
  window.location.href = "/Front_end/landing_page/index.html";
});
