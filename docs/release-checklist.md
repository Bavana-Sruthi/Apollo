# Before a release

Nothing here publishes anything. That is the last step, and only the owner takes it.

- [ ] `VERSION`: `APP` in `apps/nexus/services/safekeeping.py`, `apps/browser/package.json`, `CHANGELOG.md`
- [ ] Engine tests, all of them: `uv run pytest`
- [ ] Browser tests: `npm run e2e`, `npm run contrast`, `npm run lint`, `npx tsc --noEmit`
- [ ] Real model, sealed off from the internet: `benchmarks.sealed`
- [ ] Real model, the whole computer disconnected: `npm run offline` (pull the plug yourself)
- [ ] The whole thing against its targets: `benchmarks.targets`. Compare with the last `docs/benchmarks-*.md`
- [ ] `npm audit`, `uvx pip-audit`
- [ ] Migrations: an archive of the last release opens, is backed up first, and has everything
- [ ] `python scripts/release.py`. Read the list of files in the ZIP
- [ ] `scripts/validate_release.py`: installs, uses, closes, backs up and restores that very ZIP with the real model
- [ ] By hand from it: `elsewhere-install.cmd`, the guide, find a world, close
- [ ] The same on a computer that has never had it
- [ ] Known limitations are still true, and complete
- [ ] A licence has been chosen. **There is none yet**, so nobody else may use the source
- [ ] Tag, push and publish the ZIP with `SHA256SUMS`: **only with the owner's approval**
