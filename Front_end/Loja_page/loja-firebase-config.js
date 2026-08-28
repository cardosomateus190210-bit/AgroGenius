import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-app.js";
import { getAuth } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-auth.js";
import { getFirestore } from "https://www.gstatic.com/firebasejs/10.12.5/firebase-firestore.js";

const firebaseConfig = {
  apiKey: "AIzaSyBkzV7Pg_o6kfQHj-ShjvwWGDrosARNsnQ",
  authDomain: "agro-genius-26.firebaseapp.com",
  projectId: "agro-genius-26",
  storageBucket: "agro-genius-26.firebasestorage.app",
  messagingSenderId: "941458913676",
  appId: "1:941458913676:web:35bf6894f681ac6f7dfea9",
  measurementId: "G-Y8BVTTRY6S"
};

const app = initializeApp(firebaseConfig);

export const auth = getAuth(app);
export const db = getFirestore(app);
