// ==========================================
// PONTO MIRO — REGISTRO DE PONTO
// ==========================================


// ==========================================
// ELEMENTOS
// ==========================================

const currentTimeElement =
    document.getElementById("current-time");

const currentDateElement =
    document.getElementById("current-date");

const headerDateElement =
    document.getElementById("header-date");

const actionTitle =
    document.getElementById("action-title");

const actionDescription =
    document.getElementById("action-description");

const actionLabel =
    document.getElementById("action-label");

const actionButton =
    document.getElementById("point-action-button");


// ==========================================
// REGISTROS
// ==========================================

const STORAGE_KEY = "pontoMiroRegistro";

let registro = JSON.parse(
    localStorage.getItem(STORAGE_KEY)
);


// ==========================================
// DATA ATUAL
// ==========================================

function getDataAtual() {

    const agora = new Date();

    const ano = agora.getFullYear();

    const mes = String(
        agora.getMonth() + 1
    ).padStart(2, "0");

    const dia = String(
        agora.getDate()
    ).padStart(2, "0");

    return `${ano}-${mes}-${dia}`;
}


// ==========================================
// CRIAR REGISTRO DO DIA
// ==========================================

function criarRegistro() {

    if (!registro || registro.data !== getDataAtual()) {

        registro = {
            data: getDataAtual(),
            entrada: null,
            inicioIntervalo: null,
            retorno: null,
            saida: null
        };

        salvarRegistro();
    }
}


// ==========================================
// SALVAR
// ==========================================

function salvarRegistro() {

    localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(registro)
    );
}


// ==========================================
// FORMATAR HORA
// ==========================================

function formatarHora(data) {

    if (!data) {
        return "--:--";
    }

    const horario = new Date(data);

    return horario.toLocaleTimeString(
        "pt-BR",
        {
            hour: "2-digit",
            minute: "2-digit"
        }
    );
}


// ==========================================
// RELÓGIO
// ==========================================

function atualizarRelogio() {

    const agora = new Date();

    currentTimeElement.textContent =
        agora.toLocaleTimeString(
            "pt-BR",
            {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit"
            }
        );
}


// ==========================================
// DATA NA INTERFACE
// ==========================================

function atualizarData() {

    const agora = new Date();

    const dataFormatada =
        agora.toLocaleDateString(
            "pt-BR",
            {
                weekday: "long",
                day: "2-digit",
                month: "long"
            }
        );

    const dataCapitalizada =
        dataFormatada.charAt(0).toUpperCase() +
        dataFormatada.slice(1);

    currentDateElement.textContent =
        dataCapitalizada.toUpperCase();

    headerDateElement.textContent =
        agora.toLocaleDateString(
            "pt-BR",
            {
                day: "2-digit",
                month: "long",
                year: "numeric"
            }
        );
}


// ==========================================
// ATUALIZAR FLUXO
// ==========================================

function atualizarInterface() {

    document.getElementById("entry-time")
        .textContent =
        formatarHora(registro.entrada);

    document.getElementById("break-start-time")
        .textContent =
        formatarHora(registro.inicioIntervalo);

    document.getElementById("break-end-time")
        .textContent =
        formatarHora(registro.retorno);

    document.getElementById("exit-time")
        .textContent =
        formatarHora(registro.saida);


    document.getElementById("summary-entry")
        .textContent =
        formatarHora(registro.entrada);

    document.getElementById("summary-break-start")
        .textContent =
        formatarHora(registro.inicioIntervalo);

    document.getElementById("summary-break-end")
        .textContent =
        formatarHora(registro.retorno);

    document.getElementById("summary-exit")
        .textContent =
        formatarHora(registro.saida);


    atualizarEtapas();
    atualizarAcao();
}


// ==========================================
// ETAPAS
// ==========================================

function atualizarEtapas() {

    const etapas = [
        {
            elemento: "step-entry",
            registro: registro.entrada,
            status: "entry-status",
            texto: "Registrada"
        },
        {
            elemento: "step-break-start",
            registro: registro.inicioIntervalo,
            status: "break-start-status",
            texto: "Registrado"
        },
        {
            elemento: "step-break-end",
            registro: registro.retorno,
            status: "break-end-status",
            texto: "Registrado"
        },
        {
            elemento: "step-exit",
            registro: registro.saida,
            status: "exit-status",
            texto: "Registrada"
        }
    ];


    etapas.forEach((etapa) => {

        const elemento =
            document.getElementById(
                etapa.elemento
            );

        const status =
            document.getElementById(
                etapa.status
            );


        if (etapa.registro) {

            elemento.classList.add(
                "completed"
            );

            elemento.classList.remove(
                "current"
            );

            status.textContent =
                etapa.texto;

        } else {

            elemento.classList.remove(
                "completed"
            );

            status.textContent =
                "Aguardando";
        }

    });


    definirEtapaAtual();
}


// ==========================================
// ETAPA ATUAL
// ==========================================

function definirEtapaAtual() {

    const etapas = [
        ["step-entry", registro.entrada],
        ["step-break-start", registro.inicioIntervalo],
        ["step-break-end", registro.retorno],
        ["step-exit", registro.saida]
    ];


    let etapaAtualEncontrada = false;


    etapas.forEach(([id, valor]) => {

        const elemento =
            document.getElementById(id);


        elemento.classList.remove(
            "current"
        );


        if (!valor && !etapaAtualEncontrada) {

            elemento.classList.add(
                "current"
            );

            etapaAtualEncontrada = true;
        }

    });
}


// ==========================================
// PRÓXIMA AÇÃO
// ==========================================

function obterProximaAcao() {

    if (!registro.entrada) {
        return "entrada";
    }

    if (!registro.inicioIntervalo) {
        return "inicioIntervalo";
    }

    if (!registro.retorno) {
        return "retorno";
    }

    if (!registro.saida) {
        return "saida";
    }

    return "concluido";
}


// ==========================================
// ATUALIZAR BOTÃO
// ==========================================

function atualizarAcao() {

    const proximaAcao =
        obterProximaAcao();


    if (proximaAcao === "entrada") {

        actionLabel.textContent =
            "INÍCIO DA JORNADA";

        actionTitle.textContent =
            "Registrar entrada";

        actionDescription.textContent =
            "Inicie sua jornada registrando o horário de entrada.";

        actionButton.textContent =
            "Registrar entrada";

        actionButton.disabled = false;

        return;
    }


    if (proximaAcao === "inicioIntervalo") {

        actionLabel.textContent =
            "JORNADA EM ANDAMENTO";

        actionTitle.textContent =
            "Registrar início do intervalo";

        actionDescription.textContent =
            "Ao iniciar seu intervalo, registre o horário para manter sua jornada atualizada.";

        actionButton.textContent =
            "Iniciar intervalo";

        actionButton.disabled = false;

        return;
    }


    if (proximaAcao === "retorno") {

        actionLabel.textContent =
            "INTERVALO EM ANDAMENTO";

        actionTitle.textContent =
            "Registrar retorno";

        actionDescription.textContent =
            "Registre o horário em que você retornar do intervalo.";

        actionButton.textContent =
            "Registrar retorno";

        actionButton.disabled = false;

        return;
    }


    if (proximaAcao === "saida") {

        actionLabel.textContent =
            "JORNADA EM ANDAMENTO";

        actionTitle.textContent =
            "Registrar saída";

        actionDescription.textContent =
            "Finalize sua jornada registrando o horário de saída.";

        actionButton.textContent =
            "Registrar saída";

        actionButton.disabled = false;

        return;
    }


    actionLabel.textContent =
        "JORNADA FINALIZADA";

    actionTitle.textContent =
        "Registro concluído";

    actionDescription.textContent =
        "Todos os registros da jornada de hoje foram realizados.";

    actionButton.textContent =
        "Jornada concluída";

    actionButton.disabled = true;
}


// ==========================================
// REGISTRAR PONTO
// ==========================================

function registrarPonto() {

    const agora =
        new Date().toISOString();


    const proximaAcao =
        obterProximaAcao();


    if (proximaAcao === "entrada") {

        registro.entrada = agora;

    } else if (proximaAcao === "inicioIntervalo") {

        registro.inicioIntervalo = agora;

    } else if (proximaAcao === "retorno") {

        registro.retorno = agora;

    } else if (proximaAcao === "saida") {

        registro.saida = agora;

    } else {

        return;
    }


    salvarRegistro();
    atualizarInterface();
}


// ==========================================
// EVENTO DO BOTÃO
// ==========================================

actionButton.addEventListener(
    "click",
    registrarPonto
);


// ==========================================
// INICIALIZAÇÃO
// ==========================================

criarRegistro();

atualizarRelogio();
atualizarData();
atualizarInterface();


// Atualiza o relógio a cada segundo
setInterval(
    atualizarRelogio,
    1000
);