// Launch with Electron from a non-elevated UCRT64 desktop session.
const { app, BrowserWindow } = require('electron');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

function checkModules(window) {
  const gpu = app.getAppMetrics().find(p => p.type === 'GPU');
  if (!gpu) throw Error('Missing GPU process');
  const slot = process.env.CHROMIUM_TEST_SLOT;
  if (slot) {
    if (slot !== 'c' + process.versions.chrome.split('.')[0]) {
      throw Error(`Expected ${slot}, got Chromium ${process.versions.chrome}`);
    }
    const bin = process.env.CHROMIUM_TEST_BIN || path.resolve(path.dirname(process.execPath), '../../bin');
    execFileSync(path.join(bin, 'python.exe'), [
      '-B', path.join(__dirname, 'check_modules.py'), '--system-bin', bin, '--slot', slot,
      '--browser', String(process.pid), '--renderer', String(window.webContents.getOSProcessId()),
      '--gpu', String(gpu.pid)
    ], { stdio: 'inherit', windowsHide: true, timeout: 30000 });
  }
  const powershell = path.join(process.env.SystemRoot, 'System32', 'WindowsPowerShell',
                              'v1.0', 'powershell.exe');
  const modules = JSON.parse(execFileSync(powershell, [
    '-NoProfile', '-NonInteractive', '-Command',
    '[Console]::OutputEncoding = [Text.Encoding]::UTF8; ' +
      `(Get-Process -Id ${gpu.pid}).Modules.FileName | ConvertTo-Json -Compress`
  ], { encoding: 'utf8', windowsHide: true, timeout: 30000 }));
  const bin = path.resolve(path.dirname(process.execPath), '../../bin');
  for (const name of ['vulkan-1.dll', 'vk_swiftshader.dll']) {
    const matches = modules.filter(f => path.basename(f).toLowerCase() === name);
    const expected = path.join(bin, name);
    // Compare file identities so a different copy of the same version fails.
    const actual = matches.length === 1 && fs.statSync(matches[0], { bigint: true });
    const packaged = fs.statSync(expected, { bigint: true });
    if (!actual || actual.dev !== packaged.dev || actual.ino !== packaged.ino) {
      throw Error(`Expected ${expected}, GPU loaded ${JSON.stringify(matches)}`);
    }
    console.log('GPU loaded', matches[0], 'file ID', actual.ino.toString());
  }
}

// Test ANGLE's discovery of the installed manifest, even on developer machines.
delete process.env.VK_DRIVER_FILES;
delete process.env.VK_ICD_FILENAMES;
delete process.env.VK_ADD_DRIVER_FILES;
app.commandLine.appendSwitch('use-gl', 'angle');
app.commandLine.appendSwitch('use-angle', 'swiftshader');
app.commandLine.appendSwitch('enable-unsafe-swiftshader');
setTimeout(() => {
  console.error('Electron WebGL test timed out');
  app.exit(1);
}, 90000).unref();

app.whenReady().then(async () => {
  console.log('Electron', process.versions.electron, 'Chromium', process.versions.chrome);
  const window = new BrowserWindow({ show: false });
  await window.loadFile(path.join(__dirname, 'browser.html'));
  const media = process.env.CHROMIUM_TEST_SLOT === 'c160';
  const report = await window.webContents.executeJavaScript(
    media ? 'probe()' : '({webgl: render("webgl"), webgl2: render("webgl2")})');
  if (media && report.av1.frames !== 1) throw Error('AV1 round trip failed');
  console.log(JSON.stringify(report));
  checkModules(window);
  console.log('PASS Electron WebGL 1 and 2 with shared SwiftShader');
  if (media) console.log('PASS Electron AV1 encode/decode');
  app.exit(0);
}).catch(error => {
  console.error(error);
  app.exit(1);
});
