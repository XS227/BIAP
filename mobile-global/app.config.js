// Normal builds: app.json unchanged. APP_VARIANT=smbtest (EAS profile "smb-test-app"): a separate test app that installs NEXT TO the main app
// (own package, own name); everything else, including the logo, is the same.
const base = require('./app.json');
module.exports = () => {
  const cfg = base.expo;
  if (process.env.APP_VARIANT !== 'smbtest') return cfg;
  return {
    ...cfg,
    name: 'BIAP Global – SMB Beta',
    version: '0.3.38',                                   // test line only: the main app (app.json) keeps the version the public release manifest names

    scheme: 'biapglobaltest',
    extra: { ...cfg.extra, channel: 'beta' },                // own update channel: never compared with the production release manifest
    ios: { ...cfg.ios, bundleIdentifier: 'com.biap.global.smbtest' },
    android: { ...cfg.android, package: 'com.biap.global.smbtest', versionCode: 43 },
  };
};
