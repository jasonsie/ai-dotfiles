// `npx ai-dotfiles pack`, typed in a person's folder: one bundle.tgz there, for a machine with no network. It holds
// one folder, ai-dotfiles-<version>/: the installer's package and every plugin config.json names, in its plugins/,
// with their checksums; nothing of the person's folder.
'use strict';

const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const BUNDLE = 'bundle.tgz';

// `bundle` is the installer already fetched; `fetch`, `spec` and `OneLine` are the command's own.
module.exports = function pack({ person, bundle: fetched, version, fetch, spec, OneLine }) {
  // The archive's one top folder: unpacked anywhere, it mixes with nothing already there.
  const top = `ai-dotfiles-${version}`;
  const bundle = path.join(path.dirname(fetched), top);
  fs.renameSync(fetched, bundle);
  const installSh = path.join(bundle, 'install.sh');
  const step = (command, stdout = 'inherit') =>
    spawnSync('sh', [installSh, command], { cwd: person, encoding: 'utf8', stdio: ['inherit', stdout, 'inherit'] });
  // Every plugin, not only those this machine still needs: the other machine has none of them.
  const named = step('named', 'pipe');
  if (named.status !== 0) return named.status ?? 1;
  const plugins = named.stdout.split('\n').filter(Boolean).map((line) => JSON.parse(line));
  for (const plugin of plugins) fetch(spec(plugin, person), path.join(bundle, 'plugins', plugin.name));
  for (const command of ['record', 'seal']) {
    const done = step(command);
    if (done.status !== 0) return done.status ?? 1;
  }
  // Written beside its name and renamed over it, so a pack that stops leaves an earlier bundle whole.
  const out = path.join(person, BUNDLE);
  const partial = `${out}.${process.pid}.partial`;
  try {
    // COPYFILE_DISABLE: macOS tar would add a `._` file per extended attribute, which another system unpacks.
    // The two options leave out this machine's attributes (GNU tar warns of each) and its user and group names.
    const tar = spawnSync('tar', ['--no-xattrs', '--numeric-owner', '-czf', partial, '-C', path.dirname(bundle), top],
                          { env: { ...process.env, COPYFILE_DISABLE: '1' }, encoding: 'utf8' });
    if (tar.status !== 0) throw new OneLine(`could not write ${BUNDLE}: ${(tar.stderr || '').trim()}`);
    fs.renameSync(partial, out);
  } finally {
    fs.rmSync(partial, { force: true });
  }
  console.log(`${BUNDLE}: the installer and ${plugins.length} plugin(s). On the other machine, unpack it anywhere `
              + `(tar -xzf ${BUNDLE}) and run ${top}/install.sh from your config folder.`);
  return 0;
};
