#!/usr/bin/env node
// `npx ai-dotfiles init`, typed in an empty folder, writes a person's folder with this package's own installer.
// `npx ai-dotfiles [check|pack]`, typed in a person's folder: fetch the installer config.json names, and each plugin that
// does not exist yet, into a temporary folder laid out as a bundle; run that installer's install.sh on this folder;
// remove the temporary folder, whatever happened. Kept thin: what a run does is install.sh's; this only fetches.
'use strict';

const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const USAGE = 'usage: npx github:jasonsie/ai-dotfiles#v<version> [init|check|pack]';
const MIN_NPM = 11;

class OneLine extends Error {}

function main(argv) {
  if (process.platform === 'win32') throw new OneLine('Windows is not supported; run it in WSL');
  const command = argv[0] ?? 'run';
  if (argv.length > 1 || !['init', 'run', 'check', 'pack'].includes(command)) throw new OneLine(USAGE);
  const person = process.cwd();
  if (command === 'init') {  // no config.json names an installer yet: this package is the one
    const own = spawnSync('sh', [path.join(__dirname, '..', 'install.sh'), 'init'], { cwd: person, stdio: 'inherit' });
    return own.status ?? 1;
  }
  const installer = readConfig(person).installer;
  if (!installer?.source || !installer?.version) {
    throw new OneLine('config.json names no installer: "installer": {"source": "…", "version": "…"}');
  }
  requireNpm();
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'ai-dotfiles-'));
  // Ctrl-C reaches install.sh too, which stops on its own; this process stays to remove the temporary folder.
  const stay = () => {};
  process.on('SIGINT', stay);
  process.on('SIGTERM', stay);
  try {
    const bundle = path.join(temp, 'installer');
    fetch(spec(installer, person), bundle, temp);
    const fetched = JSON.parse(fs.readFileSync(path.join(bundle, 'package.json'), 'utf8')).version;
    if (fetched !== installer.version) {
      throw new OneLine(`the installer fetched is ${fetched}; config.json names ${installer.version}`);
    }
    if (command === 'pack') {
      const into = (packageSpec, folder) => fetch(packageSpec, folder, temp);
      return require('./pack.js')({ person, bundle, version: fetched, fetch: into, spec, OneLine });
    }
    const installSh = path.join(bundle, 'install.sh');
    const needed = spawnSync('sh', [installSh, 'needed'], { cwd: person, encoding: 'utf8',
                                                          stdio: ['inherit', 'pipe', 'inherit'] });
    if (needed.status !== 0) return needed.status ?? 1;
    const plugins = needed.stdout.split('\n').filter(Boolean).map((line) => JSON.parse(line));
    for (const plugin of plugins) fetch(spec(plugin, person), path.join(bundle, 'plugins', plugin.name), temp);
    if (plugins.length) {
      const recorded = spawnSync('sh', [installSh, 'record'], { cwd: person, stdio: 'inherit' });
      if (recorded.status !== 0) return recorded.status ?? 1;
    }
    // Says the folder is this run's own fetch: install.sh refuses any other that holds no bundle record.
    const env = { ...process.env, AI_DOTFILES_FETCHED: bundle };
    const ran = spawnSync('sh', [installSh, command], { cwd: person, stdio: 'inherit', env });
    return ran.status ?? 130;
  } finally {
    fs.rmSync(temp, { recursive: true, force: true });
    process.off('SIGINT', stay);
    process.off('SIGTERM', stay);
  }
}

function readConfig(person) {
  let text;
  try {
    text = fs.readFileSync(path.join(person, 'config.json'), 'utf8');
  } catch {
    throw new OneLine(`no config.json in ${person}; run it in your config folder`);
  }
  try {
    return JSON.parse(text);
  } catch (error) {
    throw new OneLine(`config.json: not readable as JSON (${error.message})`);
  }
}

// The npm spec of an entry: a folder as it is, a repo at its release tag (or the entry's own tag), else a registry
// name at its exact version (D13). A plugin's release tag is `<name>--v<version>`, as `claude plugin tag` writes it;
// the installer's entry has no name, and its tag is `v<version>`.
function spec({ name, source, version, tag }, person) {
  if (/^(\.|\/|~|file:)/.test(source)) {
    return path.resolve(person, source.replace(/^file:/, '').replace(/^~(?=\/|$)/, os.homedir()));
  }
  if (/^(github|gitlab|bitbucket|git|git\+[a-z]+):/.test(source) || /^[\w.-]+\/[\w.-]+$/.test(source)) {
    return `${source}#${tag || (name ? `${name}--v${version}` : `v${version}`)}`;
  }
  return `${source}@${version}`;
}

// npm before 11 runs a folder source's `prepare` script while packing it, whatever `--ignore-scripts` says, so the
// fetch below would break its promise there: refuse before anything is fetched.
function requireNpm() {
  const asked = spawnSync('npm', ['--version'], { encoding: 'utf8',
                                                env: { ...process.env, NODE_DISABLE_COMPILE_CACHE: '1' } });
  if (asked.error) throw new OneLine(`npm is needed to fetch: ${asked.error.message}`);
  const version = (asked.stdout || '').trim();
  if (!(parseInt(version, 10) >= MIN_NPM)) {
    throw new OneLine(`needs npm ${MIN_NPM} or newer (this is ${version || 'unknown'}): an older npm runs a package's ` +
                      'prepare script while fetching it; `npm install -g npm@latest`, then run it again; ' +
                      'nothing was installed');
  }
}

// `npm pack` without running any of the package's scripts, then the archive unpacked into `into`. npm's cache goes
// in the temporary folder, and its compile cache (kept in TMPDIR) is off, so a run leaves nothing behind.
function fetch(packageSpec, into, temp) {
  const packed = path.join(temp, 'packed');
  fs.mkdirSync(packed, { recursive: true });
  const env = { ...process.env, npm_config_cache: path.join(temp, 'npm-cache'), NODE_DISABLE_COMPILE_CACHE: '1',
                npm_config_update_notifier: 'false',
                npm_config_fund: 'false', npm_config_audit: 'false', npm_config_loglevel: 'error' };
  const pack = spawnSync('npm', ['pack', packageSpec, '--ignore-scripts', '--json', '--pack-destination', packed],
                         { cwd: temp, env, encoding: 'utf8' });
  if (pack.error) throw new OneLine(`npm is needed to fetch: ${pack.error.message}`);
  if (pack.status !== 0) throw new OneLine(`could not fetch ${packageSpec}: ${lastLine(pack.stderr)}`);
  const [{ filename }] = JSON.parse(pack.stdout);
  fs.mkdirSync(into, { recursive: true });
  const untar = spawnSync('tar', ['-xzf', path.join(packed, filename), '-C', into, '--strip-components=1'],
                          { encoding: 'utf8' });
  if (untar.status !== 0) throw new OneLine(`could not unpack ${filename}: ${lastLine(untar.stderr)}`);
}

function lastLine(text) {
  return (text || '').trim().split('\n').filter((line) => !/^npm error (A complete log|$)/.test(line)).pop() || '';
}

try {
  process.exitCode = main(process.argv.slice(2));
} catch (error) {
  if (!(error instanceof OneLine)) throw error;
  console.error(`ai-dotfiles: ${error.message}`);
  process.exitCode = 1;
}
