(function () {
    // Inyectar estilos del loader
    const style = document.createElement('style');
    style.textContent = `
        @keyframes vueloSuave {
            0%, 100% { transform: translateY(0px) rotate(-4deg); }
            50% { transform: translateY(-7px) rotate(3deg); }
        }
        @keyframes progreso3s {
            0% { width: 0%; }
            35% { width: 48%; }
            75% { width: 84%; }
            100% { width: 100%; }
        }
        @keyframes pulsoHalo {
            0%, 100% { transform: scale(1); opacity: 0.35; }
            50% { transform: scale(1.22); opacity: 0.12; }
        }
        .anim-avion-loader { animation: vueloSuave 1.6s ease-in-out infinite; }
        .anim-barra-3s { animation: progreso3s 3s cubic-bezier(0.22, 1, 0.36, 1) forwards; }
        .anim-halo-loader { animation: pulsoHalo 1.8s ease-in-out infinite; }
    `;
    document.head.appendChild(style);

    // Crear el contenedor del overlay en el DOM
    const overlay = document.createElement('div');
    overlay.id = 'aeroLoaderTransicion';
    overlay.className = 'hidden fixed inset-0 z-[9999] bg-[#160342]/85 backdrop-blur-md flex items-center justify-center p-4 transition-opacity duration-300';
    overlay.innerHTML = `
        <div class="bg-white rounded-3xl shadow-2xl max-w-sm w-full p-7 text-center border border-purple-100 relative overflow-hidden">
            <!-- Destello decorativo superior -->
            <div class="absolute -top-12 -right-12 w-32 h-32 rounded-full bg-purple-500/10 pointer-events-none"></div>
            <div class="absolute -bottom-12 -left-12 w-32 h-32 rounded-full bg-[#FA2A00]/10 pointer-events-none"></div>

            <!-- Ícono central con halo pulsante -->
            <div class="relative w-20 h-20 mx-auto mb-5 flex items-center justify-center">
                <div class="anim-halo-loader absolute inset-0 rounded-3xl bg-[#4300D2]"></div>
                <div class="relative w-16 h-16 rounded-2xl bg-gradient-to-br from-[#270570] to-[#4300D2] text-white flex items-center justify-center shadow-lg">
                    <svg class="w-8 h-8 anim-avion-loader" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>
                    </svg>
                </div>
            </div>

            <h3 id="loaderTitulo" class="text-base font-extrabold text-slate-900 tracking-tight">
                Preparando tu vuelo...
            </h3>
            <p id="loaderSubtitulo" class="text-xs text-slate-500 mt-1.5 leading-relaxed">
                Verificando disponibilidad y tarifas actualizadas
            </p>

            <!-- Barra de progreso de 3 segundos -->
            <div class="w-full h-2 bg-slate-100 rounded-full overflow-hidden mt-5 p-0.5 border border-slate-200/70">
                <div id="loaderBarraProgreso" class="h-full bg-gradient-to-r from-[#4300D2] via-[#6D28D9] to-[#FA2A00] rounded-full"></div>
            </div>

            <div class="mt-3 flex items-center justify-center gap-1.5 text-[11px] font-bold text-[#4300D2]">
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping"></span>
                <span id="loaderPasoTexto">Conectando con aerolínea...</span>
            </div>
        </div>
    `;
    document.addEventListener('DOMContentLoaded', () => {
        document.body.appendChild(overlay);
    });

    // Función global para navegar con transición de 3 segundos
    window.navegarConLoader = function (urlDestino, opciones = {}) {
        const {
            titulo = 'Preparando tu vuelo...',
            subtitulo = 'Verificando disponibilidad y tarifas actualizadas',
            pasos = [
                'Verificando cupos en cabina...',
                'Calculando tasas e impuestos...',
                '¡Todo listo!'
            ],
            duracionMs = 3000
        } = opciones;

        const elOverlay = document.getElementById('aeroLoaderTransicion');
        const elTitulo = document.getElementById('loaderTitulo');
        const elSub = document.getElementById('loaderSubtitulo');
        const elPaso = document.getElementById('loaderPasoTexto');
        const elBarra = document.getElementById('loaderBarraProgreso');

        elTitulo.textContent = titulo;
        elSub.textContent = subtitulo;
        elPaso.textContent = pasos[0];

        // Reiniciar animación de barra
        elBarra.classList.remove('anim-barra-3s');
        void elBarra.offsetWidth;
        elBarra.classList.add('anim-barra-3s');

        elOverlay.classList.remove('hidden');

        // Cambiar subtítulos dinámicos durante los 3 segundos
        setTimeout(() => { if (pasos[1]) elPaso.textContent = pasos[1]; }, 1000);
        setTimeout(() => { if (pasos[2]) elPaso.textContent = pasos[2]; }, 2150);

        setTimeout(() => {
            window.location.href = urlDestino;
        }, duracionMs);
    };
})();