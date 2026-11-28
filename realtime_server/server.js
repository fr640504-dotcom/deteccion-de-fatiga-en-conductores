const path = require('path');
const http = require('http');
const express = require('express');
const cors = require('cors');
const { Server } = require('socket.io');

const PORT = process.env.PORT || 3000;
const MAX_EVENTS = 50;

const app = express();
app.use(cors());
app.use(express.json({ limit: '1mb' }));
app.use(express.static(path.join(__dirname, 'public')));

const server = http.createServer(app);
const io = new Server(server, {
  cors: {
    origin: '*',
    methods: ['GET', 'POST'],
  },
});

let latestTelemetry = {
  timestamp: null,
  rostro_detectado: false,
  metricas: {
    frotar_ojo_mano_1: { conteo: 0, activo: false, lado: null, duraciones: [] },
    frotar_ojo_mano_2: { conteo: 0, activo: false, lado: null, duraciones: [] },
    parpadeo: { conteo: 0, ojos_cerrados: false },
    microsueno: { conteo: 0, alerta: false, duraciones: [] },
    cabeceo: { conteo: 0, cabeza_abajo: false, posicion: '', alerta: false, duraciones: [] },
    bostezo: { conteo: 0, boca_abierta: false, duraciones: [] },
  },
  eventos: [],
};

let recentEvents = [];

app.post('/api/telemetry', (req, res) => {
  const payload = req.body;
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return res.status(400).json({ ok: false, error: 'Payload inválido' });
  }

  latestTelemetry = payload;
  io.emit('drowsiness:state', latestTelemetry);

  const incomingEvents = Array.isArray(payload.events)
    ? payload.events
    : Array.isArray(payload.eventos)
      ? payload.eventos
      : [];

  for (const event of incomingEvents) {
    recentEvents.unshift(event);
    if (recentEvents.length > MAX_EVENTS) {
      recentEvents = recentEvents.slice(0, MAX_EVENTS);
    }
    io.emit('drowsiness:event', event);
  }

  return res.json({ ok: true });
});

app.get('/api/status', (_req, res) => {
  res.json({
    ok: true,
    connectedClients: io.engine.clientsCount,
    latestTelemetry,
    recentEvents,
  });
});

app.post('/api/reset', (_req, res) => {
  recentEvents = [];
  io.emit('drowsiness:history', recentEvents);
  res.json({ ok: true });
});

io.on('connection', (socket) => {
  socket.emit('drowsiness:state', latestTelemetry);
  socket.emit('drowsiness:history', recentEvents);

  socket.on('drowsiness:clear_events', () => {
    recentEvents = [];
    io.emit('drowsiness:history', recentEvents);
  });
});

server.listen(PORT, () => {
  console.log(`Servidor Express + Socket.IO escuchando en http://localhost:${PORT}`);
});
