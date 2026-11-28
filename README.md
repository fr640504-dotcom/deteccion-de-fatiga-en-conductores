# Detección de Fatiga en Conductores (`deteccion-de-fatiga-en-conductores`)

Sistema de **Visión por Computadora en tiempo real** para detectar signos de somnolencia y fatiga en conductores a partir de video en vivo (cámara integrada o **Camo Studio**), con interfaz de escritorio en **Flet**, backend en **FastAPI**, monitor web en tiempo real con **Express.js + Socket.IO** y alerta de voz automática en español.

---

## Cómo funciona (Visión por Computadora)

Este proyecto **no entrena una red neuronal convolucional (RNC) propia**. Combina modelos preentrenados de **Google MediaPipe** con **reglas geométricas y temporales** en Python:

1. **Captura y preprocesamiento (`OpenCV`):** lee frames desde la cámara (`CAP_MSMF` con respaldo `CAP_DSHOW`), ajusta resolución manteniendo proporción (`640x480` / `640x360`), convierte `BGR → RGB` y codifica en JPEG binario.
2. **Extracción de puntos clave (`MediaPipe`):**
   - `FaceMesh` (`refine_landmarks=True`): detecta puntos clave de ojos, iris, boca, nariz y mejillas.
   - `Hands` (`model_complexity=0`): detecta los 21 puntos clave de hasta dos manos.
3. **Cálculo geométrico y conteo en tiempo real (`NumPy` + Python):** mide distancias euclidianas entre puntos clave frame a frame y confirma cada evento al superar su duración mínima (con tolerancia a micro-cortes de seguimiento `grace_period`).

### Eventos detectados y umbrales actuales

| Evento | Lógica de detección | Tiempo mínimo | Tolerancia (`grace_period`) |
| :--- | :--- | :--- | :--- |
| **Parpadeo** | Cierre simultáneo de ambos párpados | `0 s` (instantáneo) | — |
| **Frotar ojo (1ra / 2da mano)** | Distancia de cualquier dedo al ojo `< 45 px` | `0.6 s` | `0.35 s` |
| **Bostezo** | Apertura entre labios mayor a referencia del mentón | `1.5 s` | `0.30 s` |
| **Cabeceo (`pitch`)** | Inclinación de cabeza hacia abajo según nariz/mejillas | `1.5 s` | `0.25 s` |
| **Microsueño** | Ambos ojos cerrados de forma continua | `1.5 s` | `0.25 s` |

- **Alerta de voz:** cada vez que se detecta un **microsueño**, el backend reproduce de forma asíncrona una alerta en español (**`"¡Levántate!"`**) mediante `winsound` con un audio WAV pre-renderizado (`alerts/levantate.wav`, generado automáticamente al iniciar).

---

## Arquitectura del sistema

```text
[ Cámara / Camo Studio ]
          │
          ▼  (captura desacoplada ~30 FPS, JPEG binario)
[ Interfaz Flet (main.py) ] ──ws://localhost:8000/ws_fast──▶ [ Backend FastAPI (app.py) ]
                                                                   │
                                        ┌──────────────────────────┴──────────────────────────┐
                                        ▼                                                     ▼
                        [ Respuesta JPEG (sketch + HUD) ]                    [ POST /api/telemetry (async) ]
                                                                                              │
                                                                                              ▼
                                                                             [ Express + Socket.IO (:3000) ]
                                                                                              │
                                                                                              ▼
                                                                             [ Monitor Web (localhost:3000) ]
```

### Estructura principal
- `app.py`: servidor **FastAPI** con WebSockets `/ws_fast` (binario de baja latencia) y `/ws` (JSON/Base64 compatible con `client.py`), puente asíncrono `TelemetryPublisher` y `VoiceAlert`.
- `main.py` y `gui/`: aplicación de escritorio **Flet** en español con selector de cámara (`Cámara 0 Laptop`, `Cámara 1`, `Cámara 2 Camo`).
- `drowsiness_processor/`:
  - `extract_points/`: extracción de puntos faciales (`FaceMesh`) y manos (`Hands`).
  - `data_processing/`: cálculo de distancias euclidianas.
  - `drowsiness_features/`: lógica de detección en tiempo real para `eye_rub`, `flicker_and_microsleep`, `pitch` y `yawn`.
  - `visualization/`: dibujo de malla facial, manos y HUD en español sobre el video.
  - `reports/`: registro de eventos en CSV y generación de reporte JSON.
- `realtime_server/`: servidor **Express.js + Socket.IO** (`server.js`) y dashboard web en tiempo real (`public/index.html`).

---

## Requisitos

- **Sistema operativo:** Windows 10 / 11 (para `winsound` y voz SAPI; el procesamiento base funciona en Linux/macOS).
- **Python:** **3.11** (recomendado; las versiones fijadas en `requirements.txt` como `jaxlib==0.4.31` y `mediapipe==0.10.14` no son compatibles con Python 3.13+).
- **Node.js:** v18+ (para el servidor Express + Socket.IO).

### Librerías principales de Visión por Computadora
- `opencv-python==4.10.0.84` y `opencv-contrib-python==4.10.0.84`
- `mediapipe==0.10.14`
- `numpy==2.0.1`

---

## Instalación

### 1. Clonar el repositorio
```bash
git clone https://github.com/fr640504-dotcom/deteccion-de-fatiga-en-conductores.git
cd deteccion-de-fatiga-en-conductores
```

### 2. Crear entorno virtual con Python 3.11 e instalar dependencias
En Windows (PowerShell):
```powershell
# Usando uv (recomendado si tienes Python 3.13+ en el sistema)
uv python install 3.11
uv venv --python 3.11 --seed venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Instalar dependencias del servidor en tiempo real (Node.js)
```powershell
cd realtime_server
npm install
cd ..
```

---

## Ejecución

Abre 3 terminales (o ejecuta los servidores en segundo plano):

1. **Iniciar servidor Express + Socket.IO (puerto `3000`):**
```powershell
node realtime_server/server.js
```

2. **Iniciar backend FastAPI (puerto `8000`):**
```powershell
.\venv\Scripts\uvicorn.exe app:app --host 0.0.0.0 --port 8000
```

3. **Iniciar interfaz de escritorio Flet:**
```powershell
.\venv\Scripts\python.exe main.py
```

4. *(Opcional)* Abre **`http://localhost:3000`** en tu navegador para ver el **Monitor de Somnolencia en Tiempo Real**.

---

## API y Eventos Socket.IO (`realtime_server`)

- **Endpoints REST:**
  - `POST /api/telemetry`: recibe la telemetría enviada desde Python y la retransmite por Socket.IO.
  - `GET /api/status`: devuelve clientes conectados, último estado (`latestTelemetry`) y últimos 50 eventos (`recentEvents`).
  - `POST /api/reset`: limpia el historial de eventos.
- **Eventos Socket.IO:**
  - `drowsiness:state`: métricas y estados activos en vivo (`parpadeo`, `frotar_ojo_mano_1`, `frotar_ojo_mano_2`, `bostezo`, `microsueno`, `cabeceo`, `rostro_detectado`).
  - `drowsiness:event`: evento puntual disparado al instante cuando ocurre.
  - `drowsiness:history`: historial de eventos recientes.
