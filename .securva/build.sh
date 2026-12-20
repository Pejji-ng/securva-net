#!/bin/sh
# Securva pre-launch gate (Cloudflare Pages build command: sh .securva/build.sh, output dir: dist).
# Copies only the public site into dist/ (no .git, CI config, worker source, internal READMEs or
# tooling), then runs the Securva check on exactly those files. A failed check fails the build.
set -e
rm -rf dist && mkdir dist
tar --exclude=./.git --exclude=./.github --exclude=./.securva --exclude=./dist --exclude=./worker --exclude=./drafts --exclude=./functions --exclude=./content --exclude=./snapshot \
    --exclude=./snapshot/docs --exclude=./snapshot/pdf-template --exclude=./snapshot/sample \
    --exclude='./README*' --exclude='*.md' --exclude='./.gitignore' --exclude='./CLAUDE*' -cf - . | tar -xf - -C dist
python3 .securva/check.py dist --site "${CF_PAGES_URL:-local}"
