#!/bin/sh
# Bundles the React UI into ui/dist (needs esbuild + react, react-dom, react-icons)
cd "$(dirname "$0")"; mkdir -p dist
NODE_PATH=${NODE_PATH:-/opt/npm-tools/node_modules} ${ESBUILD:-/opt/npm-tools/node_modules/.bin/esbuild} src/main.jsx --bundle --minify --jsx=automatic --loader:.js=jsx --outfile=dist/app.js --log-level=warning
cp src/style.css dist/style.css; cp src/index.html dist/index.html; cp src/favicon.svg dist/favicon.svg; cp src/favicon-32.png src/icon-192.png src/logo.png dist/ 2>/dev/null; true
