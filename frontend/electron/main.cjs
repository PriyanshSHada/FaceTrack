const { app, BrowserWindow, dialog } = require('electron');
const net = require('node:net');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

let apiUrl;
let backend;
let backendError;
let backendReady = false;
let isQuitting = false;

function appResourcePath(...parts) {
  const base = app.isPackaged
    ? process.resourcesPath
    : path.join(__dirname, '..', 'build');
  return path.join(base, ...parts);
}

async function findFreePort() {
  const server = net.createServer();
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const { port } = server.address();
  await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  return port;
}

async function waitForBackend() {
  const deadline = Date.now() + 180_000;
  let lastError;

  while (Date.now() < deadline) {
    if (backendError) throw backendError;
    if (backend.exitCode !== null) {
      throw new Error(`Backend exited with code ${backend.exitCode}.`);
    }
    try {
      const response = await fetch(`${apiUrl}/health`, {
        signal: AbortSignal.timeout(1_500),
      });
      if (response.ok) return;
      lastError = new Error(`Backend health check returned ${response.status}.`);
    } catch (error) {
      lastError = error;
    }
    await new Promise(resolve => setTimeout(resolve, 500));
  }

  throw new Error(`Backend did not become ready: ${lastError?.message || 'timeout'}`);
}

function startBackend(port) {
  const executable = path.join(
    process.resourcesPath,
    'backend',
    process.platform === 'win32' ? 'facetrack-api.exe' : 'facetrack-api',
  );
  const modelRoot = path.join(process.resourcesPath, 'model');
  const dataDir = app.getPath('userData');
  fs.mkdirSync(dataDir, { recursive: true });
  const log = fs.createWriteStream(path.join(dataDir, 'backend.log'), { flags: 'a' });

  backend = spawn(executable, [], {
    cwd: dataDir,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
    env: {
      ...process.env,
      FACETRACK_DATA_DIR: dataDir,
      FACETRACK_MODEL_ROOT: modelRoot,
      FACETRACK_PORT: String(port),
      PYTHONUNBUFFERED: '1',
    },
  });
  backend.stdout.pipe(log);
  backend.stderr.pipe(log);
  backend.once('error', error => {
    backendError = error;
    log.write(`Could not start local backend: ${error.stack || error}\n`);
  });
  backend.once('exit', (code, signal) => {
    if (isQuitting) return;
    log.write(`Local backend exited (code=${code}, signal=${signal}).\n`);
    if (!backendReady) return;
    dialog.showErrorBox(
      'FaceTrack engine stopped',
      `The local engine stopped unexpectedly. See the log at:\n${path.join(dataDir, 'backend.log')}`,
    );
    app.quit();
  });
}

async function createWindow() {
  const window = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1050,
    minHeight: 700,
    show: false,
    backgroundColor: '#0d1117',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  const splash = `
    <html><body style="margin:0;background:#0d1117;color:#e8f0fc;font:16px system-ui;display:grid;place-items:center;height:100vh">
      <div style="text-align:center"><h1>FaceTrack</h1><p>Starting the local analysis engine…</p></div>
    </body></html>`;
  await window.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(splash)}`);
  window.show();
  return window;
}

async function loadApplication(window) {
  const port = new URL(apiUrl).port;
  await window.loadFile(appResourcePath('frontend', 'dist', 'index.html'), {
    query: { apiPort: port },
  });
}

app.whenReady().then(async () => {
  if (!app.isPackaged) {
    dialog.showErrorBox('FaceTrack', 'Run FaceTrack from its packaged Windows or Linux installer.');
    app.quit();
    return;
  }

  let window;
  try {
    window = await createWindow();
    const port = await findFreePort();
    apiUrl = `http://127.0.0.1:${port}`;
    startBackend(port);
    await waitForBackend();
    await loadApplication(window);
    backendReady = true;
  } catch (error) {
    if (backend) backend.kill();
    dialog.showErrorBox(
      'FaceTrack could not start',
      `${error.message}\n\nDiagnostic log: ${path.join(app.getPath('userData'), 'backend.log')}`,
    );
    app.quit();
  }
});

app.on('before-quit', () => {
  isQuitting = true;
  if (backend && backend.exitCode === null) backend.kill();
});

app.on('window-all-closed', () => app.quit());
