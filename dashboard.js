// ==========================================
// PONTO MIRO — DASHBOARD
// ==========================================

const STORAGE_KEY = "pontoMiroRegistro";

const registro = JSON.parse(
    localStorage.getItem(STORAGE_KEY)
);


// ==========================================
// ELEMENTOS
// ==========================================

const dashboardTime =
    document.getElementById("dashboard-time");

const dashboardStatus =
    document.getElementById("dashboard-status");

const dashboardStatusDescription =
    document.getElementById("dashboard-status-description");

const dashboardAction =
    document.getElementById("dashboard-action");


// ==========================================
// FORMATAR HORA
// ==========================================

function formatarHora(data) {

    if (!data) {
        return "--:--";
    }

    return new Date(data).toLocaleTimeString(
        "pt-BR",
        {
            hour: "2-digit",
            minute: "2-digit"
        }
    );
}


// ==========================================
// CALCULAR TEMPO
// ==========================================

function calcularHorasTrabalhadas() {

    if (!registro || !registro.entrada) {
        return 0;
    }

    const entrada =
        new Date(registro.entrada);


    const fim =
        registro.saida
            ? new Date(registro.saida)
            : new Date();


    let tempo =
        fim - entrada;


    // Remove o intervalo da jornada
    if (
        registro.inicioIntervalo &&
        registro.retorno
    ) {

        const inicioIntervalo =
            new Date(registro.inicioIntervalo);

        const retorno =
            new Date(registro.retorno);

        tempo -=
            retorno - inicioIntervalo;
    }


    return Math.max(
        tempo,
        0
    );
}


// ==========================================
// FORMATAR DURAÇÃO
// ==========================================

function formatarDuracao(tempo) {

    const minutos =
        Math.floor(
            tempo / 60000
        );

    const horas =
        Math.floor(
            minutos / 60
        );

    const minutosRestantes =
        minutos % 60;


    return (
        String(horas).padStart(2, "0") +
        "h" +
        String(minutosRestantes).padStart(2, "0")
    );
}


// ==========================================
// ATUALIZAR RESUMO
// ==========================================

function atualizarResumo() {

    if (!registro) {
        return;
    }


    const entrada =
        document.getElementById(
            "dashboard-entry"
        );

    const inicioIntervalo =
        document.getElementById(
            "dashboard-break-start"
        );

    const retorno =
        document.getElementById(
            "dashboard-break-end"
        );

    const saida =
        document.getElementById(
            "dashboard-exit"
        );

    const carga =
        document.getElementById(
            "dashboard-worked"
        );


    if (entrada) {
        entrada.textContent =
            formatarHora(
                registro.entrada
            );
    }

    if (inicioIntervalo) {
        inicioIntervalo.textContent =
            formatarHora(
                registro.inicioIntervalo
            );
    }

    if (retorno) {
        retorno.textContent =
            formatarHora(
                registro.retorno
            );
    }

    if (saida) {
        saida.textContent =
            formatarHora(
                registro.saida
            );
    }

    if (carga) {
        carga.textContent =
            formatarDuracao(
                calcularHorasTrabalhadas()
            );
    }
}


// ==========================================
// STATUS ATUAL
// ==========================================

function atualizarStatus() {

    if (!registro) {

        dashboardStatus.textContent =
            "Nenhum registro";

        dashboardStatusDescription.textContent =
            "Registre sua entrada para iniciar a jornada.";

        return;
    }


    if (!registro.entrada) {

        dashboardStatus.textContent =
            "Jornada não iniciada";

        dashboardStatusDescription.textContent =
            "Registre sua entrada para iniciar a jornada.";

        dashboardAction.textContent =
            "Registrar entrada";

        dashboardAction.href =
            "ponto.html";

        return;
    }


    if (
        registro.inicioIntervalo &&
        !registro.retorno
    ) {

        dashboardStatus.textContent =
            "Intervalo em andamento";

        dashboardStatusDescription.textContent =
            "Seu intervalo começou às " +
            formatarHora(
                registro.inicioIntervalo
            ) +
            ".";

        dashboardAction.textContent =
            "Registrar retorno";

        dashboardAction.href =
            "ponto.html";

        return;
    }


    if (
        registro.retorno &&
        !registro.saida
    ) {

        dashboardStatus.textContent =
            "Jornada em andamento";

        dashboardStatusDescription.textContent =
            "Você retornou do intervalo às " +
            formatarHora(
                registro.retorno
            ) +
            ".";

        dashboardAction.textContent =
            "Registrar saída";

        dashboardAction.href =
            "ponto.html";

        return;
    }


    if (registro.saida) {

        dashboardStatus.textContent =
            "Jornada finalizada";

        dashboardStatusDescription.textContent =
            "Sua jornada foi encerrada às " +
            formatarHora(
                registro.saida
            ) +
            ".";

        dashboardAction.textContent =
            "Ver registro";

        dashboardAction.href =
            "ponto.html";
    }
}


// ==========================================
// RELÓGIO
// ==========================================

function atualizarRelogio() {

    if (!dashboardTime) {
        return;
    }

    dashboardTime.textContent =
        new Date().toLocaleTimeString(
            "pt-BR",
            {
                hour: "2-digit",
                minute: "2-digit"
            }
        );
}


// ==========================================
// INICIALIZAÇÃO
// ==========================================

atualizarResumo();
atualizarStatus();
atualizarRelogio();

setInterval(
    atualizarRelogio,
    1000
);