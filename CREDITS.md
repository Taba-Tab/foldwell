# Credits

No 3D models, photos, textures, icons or sounds from other people are used. The paper pieces, the drawings from above, all pictures
and all texts were made for this project. Foldwell, its people, customers, addresses, orders and prices are invented.

## Fonts

| Font | Made by | License |
| --- | --- | --- |
| Bricolage Grotesque, package `@fontsource-variable/bricolage-grotesque` | The Bricolage Grotesque Project Authors (Mathieu Triay) | SIL Open Font License 1.1 |
| Hanken Grotesk, package `@fontsource-variable/hanken-grotesk` | The Hanken Grotesk Project Authors (Alfredo Marco Pradil) | SIL Open Font License 1.1 |

The headline font of the website is a smaller cut of Bricolage Grotesque with one width and one weight (`backend/scripts/make_web_font.py`).
The PDF documents use fixed cuts of both fonts (`backend/scripts/make_pdf_fonts.py`). The license texts lie beside the font files in
`frontend/src/styles/fonts/` and `backend/app/documents/fonts/`.

## Libraries in the website

These are sent to the browser. All of them have the MIT License.

React, React DOM, Scheduler, React Router with `@remix-run/route-pattern` and `cookie-es`, TanStack Query (`@tanstack/react-query`,
`@tanstack/query-core`), three.js.

## Libraries on the server

| License | Libraries |
| --- | --- |
| MIT | alembic, annotated-doc, annotated-types, anyio, argon2-cffi, argon2-cffi-bindings, charset-normalizer, docstring-parser, fastapi, fonttools, h11, jiter, mako, nh3, pydantic, pydantic-core, pydantic-settings, sniffio, sqlalchemy, stripe, truststore, typing-inspection, urllib3 |
| MIT-0 | cffi |
| BSD-3-Clause | click, httpcore2, httpx2, idna, jinja2, markupsafe, pycparser, python-dotenv, reportlab, starlette, uvicorn |
| Apache-2.0 | anthropic, opentelemetry-api, python-multipart, requests, tzdata |
| LGPL-3.0-only | psycopg, psycopg-binary (used unchanged, as a library) |
| MPL-2.0 | certifi (used unchanged) |
| MIT-CMU | pillow |
| PSF-2.0 | typing-extensions |

## Only for development and tests

Nothing of this is part of the running application.

| License | Tools |
| --- | --- |
| MIT | Vite with Rolldown, Vitest, `@vitejs/plugin-react`, Testing Library, jsdom, Oxlint, the type packages `@types/*`, pytest, pytest-xdist, Ruff, mypy, brotli |
| Apache-2.0 | TypeScript, Playwright, Lighthouse, fake-indexeddb, pip-audit, aiosmtpd, zopfli |
| MPL-2.0 | axe-core and `@axe-core/playwright`, Lightning CSS, Mediabunny (writes the MP4 file of the film), Hypothesis, pathspec |
| BSD-3-Clause | httpx, pypdf, pypdfium2 (with PDFium, also Apache-2.0) |

The packages that these tools bring along have MIT, ISC, BSD, Apache-2.0, BlueOak-1.0.0, MPL-2.0, CC0 or PSF licenses. Every one of them is
named with its exact version in `frontend/package-lock.json` and `backend/requirements-dev.txt`.

PostgreSQL has the PostgreSQL License. Python has the PSF License.
