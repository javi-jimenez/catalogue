#!/usr/bin/env python3
"""Genera un sitio estático de metadatos (GitHub Pages) desde los JSON.

Salida en docs/, lista para servirse como GitHub Pages:

  docs/index.json           el manifiesto (lo que existe y dónde)
  docs/data/<dataset>.json  cada dataset agregado, con JSON-LD de contexto
  docs/index.html           portada legible por humanos y por crawlers
  docs/robots.txt           permite todo, apunta al sitemap
  docs/sitemap.xml          todas las URLs de datos
  docs/llms.txt             resumen para agentes de IA
  docs/.well-known/…        descubrimiento

Regla: el sitio es una VISTA de los JSON. No se edita a mano; se regenera.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
# Dónde se sirve el sitio. Se puede sobreescribir con --base-url o con la
# variable CATALOGUE_BASE_URL, p. ej. si se publica bajo otro dominio.
DEFAULT_BASE = os.environ.get(
    "CATALOGUE_BASE_URL", "https://javi-jimenez.github.io/catalogue"
).rstrip("/")

DATASETS = {
    "entity": "Legal identity, VAT, address and founder",
    "people": "People with their ORCID and public profiles",
    "services": "Service catalogue with prices",
    "promotions": "Time-bound offers with validUntil",
    "sites": "Sites the entity operates",
    "knowledge": "What the entity can demonstrate, mapped to sectors",
}


def load(name: str) -> dict:
    return json.loads((ROOT / f"{name}.json").read_text(encoding="utf-8"))


def things() -> list[str]:
    return [t["identifier"] for t in load("index").get("dataset", [])]


def load_thing(thing: str, name: str) -> dict:
    return json.loads(
        (ROOT / "things" / thing / f"{name}.json").read_text(encoding="utf-8")
    )


def build(base: str) -> dict[Path, str]:
    files: dict[Path, str] = {}
    index = load("index")
    names = things()

    published = dict(index)
    published["url"] = f"{base}/"
    published["dataset"] = [
        {
            **entry,
            "url": f"{base}/things/{entry['identifier']}/index.json",
        }
        for entry in index.get("dataset", [])
    ]
    files[OUT / "index.json"] = json.dumps(published, ensure_ascii=False, indent=2) + "\n"

    modified_all: list[str] = []
    sitemap_urls: list[str] = []

    for thing in names:
        manifest = load_thing(thing, "index")
        listed = [
            str(d.get("url", "")).removesuffix(".json")
            for d in manifest.get("dataset", [])
        ]
        published_manifest = dict(manifest)
        published_manifest["url"] = f"{base}/things/{thing}/"
        files[OUT / "things" / thing / "index.json"] = (
            json.dumps(published_manifest, ensure_ascii=False, indent=2) + "\n"
        )
        sitemap_urls.append(f"  <url><loc>{base}/things/{thing}/index.json</loc></url>\n")

        for name in listed:
            data = load_thing(thing, name)
            modified_all.append(str(data.get("dateModified", "")))
            files[OUT / "things" / thing / f"{name}.json"] = (
                json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            )
            sitemap_urls.append(
                f"  <url><loc>{base}/things/{thing}/{name}.json</loc></url>\n"
            )

        if "services" in listed:
            for svc in load_thing(thing, "services").get("itemListElement", []):
                ident = svc["identifier"]
                single = {
                    "@context": "https://schema.org",
                    **{k: v for k, v in svc.items() if k != "@context"},
                }
                files[OUT / "things" / thing / "services" / f"{ident}.json"] = (
                    json.dumps(single, ensure_ascii=False, indent=2) + "\n"
                )
                sitemap_urls.append(
                    f"  <url><loc>{base}/things/{thing}/services/{ident}.json</loc></url>\n"
                )

    modified = max([m for m in modified_all if m], default="") or date.today().isoformat()

    files[OUT / "index.html"] = (
        INDEX_HTML.replace("{base}", base).replace("{modified}", modified)
    )
    files[OUT / "robots.txt"] = (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        "# Machine-readable: every dataset is plain JSON with schema.org types.\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    files[OUT / "sitemap.xml"] = SITEMAP.format(
        base=base, modified=modified, urls="".join(sitemap_urls)
    )
    files[OUT / "llms.txt"] = LLMS.format(
        base=base, modified=modified, things=", ".join(names),
        first=names[0] if names else "example",
    )
    files[OUT / ".well-known" / "catalogue.json"] = (
        json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "DataCatalog",
                "name": "Catalogue",
                "manifest": f"{base}/index.json",
                "format": "application/json",
                "schema": "https://schema.org",
                "things": names,
                "version": index.get("version"),
                "license": index.get("license"),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    files[OUT / ".nojekyll"] = ""
    return files


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Catalogue — metadata as JSON</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="A catalogue of things — companies, projects, sites — as plain JSON with schema.org types: services and prices, promotions, people, organisation and sites. A database without a server.">
<link rel="canonical" href="{base}/">
<script type="application/ld+json">
{jsonld}
</script>
<style>
  :root { color-scheme: light dark; }
  body { font: 16px/1.6 system-ui, sans-serif; max-width: 46rem; margin: 4rem auto; padding: 0 1.25rem; }
  h1 { font-size: 1.6rem; margin-bottom: .25rem; }
  .sub { margin-top: 0; opacity: .7; }
  table { border-collapse: collapse; width: 100%; margin: 2rem 0; }
  th, td { text-align: left; padding: .5rem; border-bottom: 1px solid rgba(128,128,128,.3); }
  code { background: rgba(128,128,128,.15); padding: .1rem .3rem; border-radius: 4px; }
  .muted { opacity: .6; font-size: .9rem; }
</style>
</head>
<body>
<h1>Catalogue</h1>
<p class="sub">Metadata as plain JSON. No server, no API key: a URL is the query.</p>

<p>Each thing is a directory. Every dataset is typed with
<a href="https://schema.org">schema.org</a>, so a consumer does not have to
invent a mapping. Fetch, parse, use.</p>

<table>
<thead><tr><th>Thing / dataset</th><th>What it holds</th><th>URL</th></tr></thead>
<tbody>
{rows}
</tbody>
</table>

<h2>Discovery</h2>
<ul>
  <li><a href="index.json">index.json</a> — manifest of datasets</li>
  <li><a href="sitemap.xml">sitemap.xml</a> — every data URL</li>
  <li><a href="llms.txt">llms.txt</a> — summary for AI agents</li>
  <li><code>.well-known/catalogue.json</code> — machine entry point</li>
</ul>

<p class="muted">Last modified {modified}. Text and data licensed
CC BY-NC-SA 4.0. Generated from
<a href="https://github.com/javi-jimenez/catalogue">the catalogue repo</a>.</p>
</body>
</html>
"""

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{base}/</loc><lastmod>{modified}</lastmod></url>
  <url><loc>{base}/index.json</loc><lastmod>{modified}</lastmod></url>
{urls}</urlset>
"""

LLMS = """# Catalogue

> A catalogue of things — companies, projects, sites — as plain JSON, typed
> with schema.org.

Everything below is authoritative and machine-readable. Fetch the JSON, do not
scrape the HTML.

- Manifest: {base}/index.json
- Things: {things}
- Datasets per thing: organization, people, services, promotions, sites, knowledge
- Format: JSON, `@context: https://schema.org`
- License: CC BY-NC-SA 4.0
- Last modified: {modified}

## How to query

1. `GET {base}/index.json` — a `DataCatalog`; `dataset[]` lists the things.
2. Pick a thing by `identifier` (e.g. `{first}`).
3. Read `{base}/things/{first}/index.json` — its `DataCatalog`.
4. Fetch any dataset, or one service at a time:
   `{base}/things/{first}/services/<id>.json`.

## Datasets

| Dataset | Type | Holds |
|:--|:--|:--|
| `organization.json` | `Organization` | Legal identity, VAT, address, founder |
| `people.json` | `ItemList` of `Person` | People, with ORCID |
| `services.json` | `OfferCatalog` of `Service` | Prices, durations |
| `promotions.json` | `ItemList` of `PromotionalOffer` | Offers; honour `validUntil` |
| `sites.json` | `ItemList` of `WebSite` | Sites the thing operates |
| `knowledge.json` | `ItemList` of articles | Whitepapers and posts, with the sector each one serves |
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera el sitio de metadatos en docs/.")
    ap.add_argument("--check", action="store_true", help="no escribe; exit 1 si difiere")
    ap.add_argument(
        "--base-url",
        default=DEFAULT_BASE,
        help=f"URL donde se sirve el sitio (por defecto {DEFAULT_BASE})",
    )
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    files = build(base)

    # JSON-LD de la portada: describe el catálogo entero.
    manifest = load("index")
    modified = max(
        (
            str(load_thing(t, n).get("dateModified", ""))
            for t in things()
            for n in [
                str(d.get("url", "")).removesuffix(".json")
                for d in load_thing(t, "index").get("dataset", [])
            ]
        ),
        default="",
    ) or date.today().isoformat()
    jsonld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "DataCatalog",
            "name": manifest["name"],
            "description": manifest["description"],
            "url": f"{base}/",
            "license": manifest.get("license"),
            "dataset": [
                {
                    "@type": "Dataset",
                    "name": t.get("name"),
                    "description": t.get("description"),
                    "url": f"{base}/things/{t['identifier']}/index.json",
                    "encodingFormat": "application/json",
                    "keywords": t.get("datasets", []),
                }
                for t in manifest.get("thing", [])
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
    rows = ""
    for thing in manifest.get("thing", []):
        slug = thing["identifier"]
        rows += (
            f'<tr><th scope="row"><a href="things/{slug}/">{escape(slug)}</a></th>'
            f'<td>{escape(str(thing.get("name", "")))}</td>'
            f'<td>{escape(str(thing.get("kind", "")))}</td></tr>'
        )
        for name in thing.get("datasets", []):
            rows += (
                f'<tr><td>&nbsp;&nbsp;<code>{name}</code></td>'
                f'<td>{escape(DATASETS.get(name, ""))}</td>'
                f'<td><a href="things/{slug}/{name}.json">'
                f'things/{slug}/{name}.json</a></td></tr>'
            )
    html_path = next(k for k in files if k.name == "index.html")
    files[html_path] = (
        files[html_path]
        .replace("{jsonld}", jsonld)
        .replace("{rows}", rows)
        .replace("{base}", base)
        .replace("{modified}", modified)
    )

    stale = []
    for path, content in files.items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        stale.append(str(path.relative_to(ROOT)))
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    if args.check:
        if stale:
            print(f"✗ sitio desactualizado ({len(stale)} ficheros). Ejecuta: make site")
            return 1
        print(f"✓ sitio al día ({len(files)} ficheros)")
        return 0
    print(f"✓ sitio generado: {len(files)} ficheros" + (f" ({len(stale)} escritos)" if stale else " (sin cambios)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
