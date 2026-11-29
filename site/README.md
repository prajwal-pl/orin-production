# Orin landing site

A self-contained static site for the Orin technical preview. It is intentionally separate from the local Next.js control center in `web/`.

Deploy the **contents of this directory** as the document root. There is no build step, no package manager, no server runtime, and no external asset request.

## Pages

| File | Purpose |
|---|---|
| `index.html` | Homepage, product explanation, OS-aware downloads, FAQ |
| `privacy.html` | Privacy policy with Google Limited Use disclosure |
| `terms.html` | Terms of service |
| `security.html` | Security model and responsible disclosure |
| `google-data.html` | Google API scope table and data handling |
| `data-deletion.html` | Local data, Google, Telegram, and website deletion steps |
| `support.html` | Support, install help, Google/Telegram troubleshooting |
| `docs.html` | Install, setup, connections, approvals, uninstall |
| `reviewers.html` | Google OAuth reviewer test path (`noindex`) |
| `404.html` | Static 404 page |

## Preview locally

```bash
python3 -m http.server 8080 --directory site
```

Open <http://127.0.0.1:8080>. The download buttons use GitHub Releases URLs, so they will 404 until a matching release asset is published.

## Deploy

The site works on any static host:

- **Netlify / Cloudflare Pages:** set the publish/output directory to `site`. `_headers` applies security and cache headers.
- **Vercel:** run `vercel --prod` from `site/`, or set the project root to `site`. `vercel.json` supplies headers.
- **GitHub Pages:** publish `site/` as the Pages root. `.nojekyll` is included.
- **Any web server:** copy the directory to the document root. Serve over HTTPS.

Do not put this behind a login, a bot challenge, or a country block. Google OAuth reviewers must be able to open the homepage, privacy policy, terms, Google data page, data deletion page, and reviewer guide without authentication.

## Current deployment

- Live site: `https://orin-web-zeta.vercel.app/`
- Vercel project: `orin-web`, connected to `prajwal-pl/orin-production`, root directory `site`
- Contact address in the site config and policies: `prajwalpl096@gmail.com`

The Vercel URL is the current preview URL. It is **not necessarily a domain you can verify for Google OAuth**. Google’s authorized-domain flow expects a domain you control, and `vercel.app` is a shared public suffix. For public OAuth verification, add a custom domain to the Vercel project and use that domain consistently:

- `assets/config.js` → `siteUrl`
- Canonical and Open Graph URLs in every HTML page
- `sitemap.xml`, `robots.txt`, and `.well-known/security.txt`
- The OAuth consent screen’s homepage, privacy, terms, and authorized domain

If the Vercel URL is accepted by Google, keep it. Otherwise, do not submit the `vercel.app` URL as the authorized domain; move the site to a domain you own and verify it in Search Console.

Use a monitored mailbox for the public support/privacy/security address. The current site points all three to the same Google account; change that if you want separate aliases or a dedicated support mailbox.

## Google Auth Platform state — 29 November 2026

- App name: `Orin`
- Support and developer contact: `prajwalpl096@gmail.com`
- App logo: uploaded from `assets/logo-120.png`
- Home page: `https://orin-web-zeta.vercel.app/`
- Privacy: `https://orin-web-zeta.vercel.app/privacy.html`
- Terms: `https://orin-web-zeta.vercel.app/terms.html`
- Authorized domain: `orin-web-zeta.vercel.app`
- Publishing status: **Production** (moved from Testing)
- Search Console: URL-prefix property `https://orin-web-zeta.vercel.app/` verified with the HTML meta tag on 29 November 2026
- Branding verification: **needs a retry after Google’s domain-registration propagation window**. The first attempt reported that the home-page URL was not registered to the owner; Google asks for up to 24 hours after Search Console verification before retrying.
- Data-access verification: blocked until branding is verified. The Audience page currently reports a **1 user / 100 user lifetime cap** for unapproved sensitive or restricted scopes.
- Scope classification from Google: `drive.file` non-sensitive; Calendar read/write and `gmail.send` sensitive; `drive.metadata.readonly` and `gmail.metadata` restricted. Restricted scopes may require a security assessment.

The meta tag is in `index.html`; keep it in place so Search Console ownership remains verified.

## After the 24-hour propagation window

1. Open **Google Auth Platform → Branding → View issues**.
2. Select **I have fixed the issues** and retry branding verification.
3. Once branding is verified, open **Verification Center → Prepare for verification**.
4. Complete the data-access verification for the requested scopes.
5. Provide the public/unlisted demo video and reviewer instructions.
6. Monitor the verification emails sent to the developer contact.
7. Do not remove the Search Console meta tag while verification is pending.

## Download assets

`assets/config.js` points at GitHub Releases. The expected asset names for `0.1.0` are:

| OS | Asset |
|---|---|
| Linux | `Orin_0.1.0_amd64.deb` |
| macOS | `Orin_0.1.0_aarch64.dmg` (Apple silicon CI preview) |
| Windows | `Orin_0.1.0_x64-setup.exe` |

Publish those exact names in the release, or update the URLs and filenames. The CI macOS job currently produces an Apple silicon DMG. Build and publish a universal DMG before claiming Intel support. The homepage detects the visitor's OS and points the primary button and matching card at the correct asset. It does not auto-download on page load.

The Linux build is the verified Stage 1 target. macOS and Windows are CI previews; keep the preview labels honest until physical-device validation is complete.

## Google Cloud / OAuth verification checklist

This site includes the public surfaces Google reviewers usually request. The remaining work is in Google Cloud Console and the verification form.

1. **Authorized domain**
   - Add the production domain (and `www` variant if used) to the OAuth consent screen’s authorized domains.
   - Verify ownership in Google Search Console for the same domain.
   - Serve the site over HTTPS at the canonical URL.

2. **OAuth consent screen**
   - App name: `Orin`
   - User support email: the production support address
   - App logo: `site/assets/logo-120.png` (120 × 120 PNG; a 512 × 512 version is also included)
   - Application home page: `https://orin-web-zeta.vercel.app/`
   - Privacy policy: `https://orin-web-zeta.vercel.app/privacy.html`
   - Terms of service: `https://orin-web-zeta.vercel.app/terms.html`
   - Developer contact: a monitored address
   - Authorized domains: the production domain without a path (use a custom domain if Google will not accept the Vercel hostname)

3. **Scopes**
   - Request only the scopes the app actually uses.
   - Use `google-data.html` for the per-scope justification.
   - Read scopes: `gmail.metadata`, `drive.metadata.readonly`, `calendar.events.readonly`.
   - Optional writes: `gmail.send`, `calendar.events`, `drive.file`.
   - Check the current Google Cloud classification for each scope. Some Gmail, Drive, and Calendar scopes are sensitive or restricted and may require additional review, including a security assessment. This repository does not claim that verification or assessment is complete.

4. **OAuth client**
   - Use an OAuth client of type **Desktop app**.
   - The app uses the authorization-code flow with PKCE and a loopback redirect on `127.0.0.1`.
   - Do not add a client secret to this static site. The desktop package handles the local flow.

5. **Demo video**
   - Record a short public or unlisted video showing: the consent screen, the local app, a read-only Gmail/Calendar flow, and the prepare → approve → run boundary for a write.
   - Use a synthetic or dedicated test account. Do not publish the private recordings in `/home/prajwal/orin-demo/`; they contain real account data.
   - Put the video URL in the verification form. Mention it on `reviewers.html` if you want a public reference.

6. **Test instructions**
   - Use `reviewers.html` as the reviewer guide.
   - If Google requires test users, add the reviewer accounts to the Google Cloud test-user list.
   - Keep the test path possible without Telegram. The local workbench is sufficient.

7. **Data deletion**
   - Use `data-deletion.html` for the deletion URL/instructions.
   - Confirm that revoking Google access, deleting `~/.orion`, and removing keyring entries are all documented.

8. **Support**
   - Use `support.html` and a monitored support email.
   - Keep `security.txt` and the security page current.

## Content to keep accurate

- Orin is a desktop/local runtime, not a hosted account service.
- Google calls go directly from the user's machine to Google.
- Read and write scopes are separate.
- Writes require a prepared action, a single-use approval, and an explicit run.
- The project does not sell Google user data, use it for ads, or use it to train generalized AI/ML models.
- The OAuth app is published but verification is pending; the Linux-verified / macOS-Windows-preview status should stay explicit until it changes.

## Security headers

`_headers` and `vercel.json` set a same-origin CSP, `nosniff`, a strict referrer policy, and a restrictive permissions policy. The site has no inline scripts or styles. If you add third-party embeds or analytics, update the policy and this document deliberately; the current privacy page says there are none.

## License and brand

The site uses the Orin name and mark from the repository. No source-code license is declared by this site. Resolve the project license before describing the project as open source.
