
    // Smooth scroll
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
      anchor.addEventListener('click', function(e) {
        const href = this.getAttribute('href');
        if (href === '#') return;
        e.preventDefault();
        document.querySelector(href)?.scrollIntoView({ behavior: 'smooth' });
      });
    });

    // Header scroll effect
    const header = document.getElementById('header');
    window.addEventListener('scroll', () => {
      header.classList.toggle('scrolled', window.scrollY > 40);
    });

    // Scroll reveal animation
    const observerOptions = { threshold: 0.15, rootMargin: '0px 0px -40px 0px' };
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          observer.unobserve(entry.target);
        }
      });
    }, observerOptions);

    document.querySelectorAll('.reveal').forEach(el => observer.observe(el));

    // Map tabs
   

    // Add reveal classes dynamically
    document.addEventListener('DOMContentLoaded', () => {
      const revealEls = document.querySelectorAll(
        '.section-tag, .section-title, .map-wrapper, .accordion, .cta-text, .cta-visual, .footer-brand, .footer-col'
      );
      revealEls.forEach(el => {
        el.classList.add('reveal');
        observer.observe(el);
      });
    });
    
document.addEventListener("DOMContentLoaded", () => {
  configurarDoisCliques("acc-umidade", "../informaçoes_page/umidade.html");
  configurarDoisCliques("acc-historico", "../Historico_page/historico.html");
  configurarDoisCliques("acc-duvidas", "../QuadroDuvidasPage/duvidas.html");
  configurarDoisCliques("acc-whatsapp", "../WhatsAppPage/whatsapp.html");
  configurarDoisCliques("acc-loja", "../Loja_page/loja.html"); // ajuste o caminho pra onde você salvar o loja.html
});

function configurarDoisCliques(id, pagina) {
  const item = document.getElementById(id);

  if (!item) {
    console.log("Não achei o accordion:", id);
    return;
  }

  const summary = item.querySelector("summary");

  summary.addEventListener("click", function (e) {
    if (item.open) {
      e.preventDefault();
      window.location.href = pagina;
    }
  });
}