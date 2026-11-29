/* Deployment configuration. Update this file when the live domain, contact
   address, or GitHub Release asset names change. */
window.ORIN_SITE_CONFIG = Object.freeze({
  siteUrl: "https://orin-web-zeta.vercel.app",
  repoUrl: "https://github.com/prajwal-pl/orin-production",
  releasesUrl: "https://github.com/prajwal-pl/orin-production/releases",
  version: "0.1.0",
  contactEmail: "prajwalpl096@gmail.com",
  privacyEmail: "prajwalpl096@gmail.com",
  securityEmail: "prajwalpl096@gmail.com",
  downloads: Object.freeze({
    linux: Object.freeze({
      name: "Linux",
      url: "https://github.com/prajwal-pl/orin-production/releases/latest/download/Orin_0.1.0_amd64.deb",
      filename: "Orin_0.1.0_amd64.deb",
      detail: "x86_64 · Debian / Ubuntu"
    }),
    macos: Object.freeze({
      name: "macOS",
      url: "https://github.com/prajwal-pl/orin-production/releases/latest/download/Orin_0.1.0_universal.dmg",
      filename: "Orin_0.1.0_universal.dmg",
      detail: "Preview · check release notes for architecture"
    }),
    windows: Object.freeze({
      name: "Windows",
      url: "https://github.com/prajwal-pl/orin-production/releases/latest/download/Orin_0.1.0_x64-setup.exe",
      filename: "Orin_0.1.0_x64-setup.exe",
      detail: "x64 · Windows 10+"
    })
  })
});
