// Cria o mapa centralizado no Brasil
const mapa = L.map("mapa").setView([-14.235, -51.925], 4);

// Camada de satélite
const camadaSatelite = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    attribution: "Tiles © Esri"
});

// Camada topográfica
const camadaTopografia = L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenTopoMap",
    maxZoom: 17
});

// Camada real de seca da ANA/SNIRH
const camadaSecaHistorica = L.tileLayer.wms("https://www.snirh.gov.br/arcgis/services/SUM/secas/MapServer/WMSServer", {
    layers: "2",
    format: "image/png",
    transparent: true,
    attribution: "ANA/SNIRH"
});

const camadaRisco = L.layerGroup().addTo(mapa);

const estilosRisco = {
    estavel: { cor: "#2ecc40", preenchimento: 0.2, nome: "Estável" },
    alerta: { cor: "#ffc400", preenchimento: 0.25, nome: "Alerta" },
    critico: { cor: "#ff4040", preenchimento: 0.25, nome: "Crítico" }
};

function popupRegiao(nome, status, descricao) {
    const estilo = estilosRisco[status];
    return `<strong>${nome}</strong><br><span style="color:${estilo.cor}"><strong>${estilo.nome}</strong></span><br><small>${descricao}</small>`;
}

// Áreas de referência para leitura rápida do risco regional no mapa.
const regioesRisco = [
    {
        nome: "Amazônia",
        status: "estavel",
        descricao: "Condição regional estável para acompanhamento.",
        pontos: [[-2, -70], [4, -67], [5, -57], [1, -51], [-7, -55], [-8, -65]]
    },
    {
        nome: "Nordeste",
        status: "critico",
        descricao: "Maior atenção para estiagem e disponibilidade hídrica.",
        pontos: [[-7, -48], [0, -48], [4, -35], [-2, -34], [-11, -37], [-18, -40], [-15, -48]]
    },
    {
        nome: "Centro-Oeste",
        status: "alerta",
        descricao: "Monitorar chuva, umidade do solo e risco de seca.",
        pontos: [[-7, -58], [-1, -56], [-2, -48], [-15, -47], [-24, -53], [-20, -60]]
    },
    {
        nome: "Sudeste",
        status: "estavel",
        descricao: "Condição geral estável, com monitoramento local.",
        pontos: [[-15, -48], [-2, -44], [-7, -35], [-23, -39], [-25, -45], [-24, -53]]
    },
    {
        nome: "Sul",
        status: "alerta",
        descricao: "Atenção para variações de chuva e temperatura.",
        pontos: [[-23, -53], [-25, -45], [-33, -49], [-34, -57], [-29, -58]]
    }
];

regioesRisco.forEach((regiao) => {
    const estilo = estilosRisco[regiao.status];
    L.polygon(regiao.pontos, {
        color: estilo.cor,
        fillColor: estilo.cor,
        fillOpacity: estilo.preenchimento,
        weight: 2
    })
        .bindTooltip(`<strong>${regiao.nome}</strong><br>Status: ${estilo.nome}<br><small>${regiao.descricao}</small>`, {
            sticky: true,
            direction: "top",
            className: `tooltip-${regiao.status}`
        })
        .bindPopup(popupRegiao(regiao.nome, regiao.status, regiao.descricao))
        .addTo(camadaRisco);
});

const pontosReferencia = [
    { nome: "Manaus", coordenadas: [-3.1, -60.0] },
    { nome: "Fortaleza", coordenadas: [-3.73, -38.52] },
    { nome: "Juazeiro do Norte", coordenadas: [-7.21, -39.32] },
    { nome: "Brasília", coordenadas: [-15.79, -47.88] },
    { nome: "São Paulo", coordenadas: [-23.55, -46.63] },
    { nome: "Porto Alegre", coordenadas: [-30.03, -51.23] }
];

pontosReferencia.forEach((ponto) => {
    const icone = L.divIcon({
        className: "ponto-referencia",
        html: `<span></span><strong>${ponto.nome}</strong>`,
        iconSize: [130, 24],
        iconAnchor: [7, 12]
    });

    L.marker(ponto.coordenadas, { icon: icone })
        .bindTooltip(`<strong>${ponto.nome}</strong><br><small>Ponto de referência</small>`, {
            direction: "top",
            offset: [0, -10],
            className: "tooltip-referencia"
        })
        .bindPopup(`<strong>${ponto.nome}</strong><br><small>Ponto de referência no mapa.</small>`)
        .addTo(camadaRisco);
});

// Começa com o mapa limpo; a camada histórica só aparece quando solicitada.
camadaSatelite.addTo(mapa);

// Pega os botões
const btnSatelite = document.querySelector("#btn-satelite");
const btnTopografia = document.querySelector("#btn-topografia");
const btnHistorico = document.querySelector("#btn-historico");
const painelAlerta = document.querySelector("#painel-alerta");

// Função para trocar o visual do mapa
function trocarMapa(tipo) {
    mapa.removeLayer(camadaSatelite);
    mapa.removeLayer(camadaTopografia);

    btnSatelite.classList.remove("ativo");
    btnTopografia.classList.remove("ativo");

    if (tipo === "satelite") {
        camadaSatelite.addTo(mapa);
        btnSatelite.classList.add("ativo");
    }

    if (tipo === "topografia") {
        camadaTopografia.addTo(mapa);
        btnTopografia.classList.add("ativo");
    }

    // Garante que a camada de seca fique por cima
    if (mapa.hasLayer(camadaSecaHistorica)) {
        camadaSecaHistorica.bringToFront();
    }
}

// Botão Satélite
btnSatelite.addEventListener("click", () => {
    trocarMapa("satelite");
});

// Botão Topografia
btnTopografia.addEventListener("click", () => {
    trocarMapa("topografia");
});

// Botão Histórico liga/desliga a camada real de seca
btnHistorico.addEventListener("click", () => {
    if (mapa.hasLayer(camadaSecaHistorica)) {
        mapa.removeLayer(camadaSecaHistorica);
        btnHistorico.classList.remove("ativo");
    } else {
        camadaSecaHistorica.addTo(mapa);
        camadaSecaHistorica.bringToFront();
        btnHistorico.classList.add("ativo");
    }
});

// Classifica o risco pelo número de registros históricos
function classificarRisco(registros) {
    if (registros === 0) {
        return {
            nivel: "Estável",
            classe: "baixo",
            texto: "Sem registro histórico de seca no período analisado."
        };
    }

    if (registros <= 5) {
        return {
            nivel: "Alerta",
            classe: "medio",
            texto: "Município com registros de seca. Precisa de monitoramento."
        };
    }

    return {
        nivel: "Crítico",
        classe: "alto",
        texto: "Município com recorrência alta de seca no histórico."
    };
}

// Ao clicar no mapa, consulta a API real da ANA/SNIRH
mapa.on("click", async (evento) => {
    const lat = evento.latlng.lat;
    const lng = evento.latlng.lng;

    const url = new URL("https://www.snirh.gov.br/arcgis/rest/services/SUM/secas/MapServer/2/query");

    url.search = new URLSearchParams({
        f: "json",
        geometry: `${lng},${lat}`,
        geometryType: "esriGeometryPoint",
        inSR: "4326",
        spatialRel: "esriSpatialRelIntersects",
        outFields: "NM_MUNICIP,NM_ESTADO,SECAS2003A,SECAS2015,SECAS2016",
        returnGeometry: "false"
    });

    try {
        const resposta = await fetch(url);
        const dados = await resposta.json();

        if (!dados.features || dados.features.length === 0) {
            L.popup()
                .setLatLng(evento.latlng)
                .setContent("Nenhum município encontrado nesse ponto.")
                .openOn(mapa);

            return;
        }

        const info = dados.features[0].attributes;

        const municipio = info.NM_MUNICIP;
        const estado = info.NM_ESTADO;
        const registros = Number(info.SECAS2003A || 0);

        const risco = classificarRisco(registros);

        L.popup()
            .setLatLng(evento.latlng)
            .setContent(`
                <strong>${municipio} - ${estado}</strong><br>
                Risco: <strong>${risco.nivel}</strong><br>
                Registros de seca: <strong>${registros}</strong><br>
                <small>${risco.texto}</small>
            `)
            .openOn(mapa);

        painelAlerta.className = `painel-alerta ${risco.classe}`;
        painelAlerta.innerHTML = `
            <strong>${risco.nivel}</strong>
            <p>${municipio} - ${estado}</p>
            <p>${risco.texto}</p>
            <span>Registros históricos de seca: ${registros}</span>
        `;
    } catch (erro) {
        console.error("Erro ao buscar dados da ANA/SNIRH:", erro);

        L.popup()
            .setLatLng(evento.latlng)
            .setContent("Erro ao consultar os dados de seca.")
            .openOn(mapa);
    }
});

// Estado inicial dos botões
btnSatelite.classList.add("ativo");
