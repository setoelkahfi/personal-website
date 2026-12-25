.PHONY: data build dev check deploy deploy-dry

# Refresh data/publications.json from the registries and GitHub (needs gh)
data:
	python3 scripts/collect.py
	python3 scripts/build.py

# Render index.html from the data
build:
	python3 scripts/build.py

# Serve the site at http://localhost:8000
dev: build
	python3 -m http.server 8000

# Check the servable files, links and list
check:
	python3 scripts/check-site.py

# Publish the site as an artifact release (see DEPLOY.md)
deploy: check
	./scripts/deploy.sh

# List what a deploy would ship, uploading nothing
deploy-dry: check
	./scripts/deploy.sh --dry-run
