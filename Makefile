.PHONY: build
build:
	hugo --cleanDestinationDir --panicOnWarning --printPathWarnings
	# Hugo emits these redirects even with disableAliases enabled.
	$(RM) dist/blog/page/1/index.html dist/shenzhen/page/1/index.html
	python3 scripts/check_site.py dist $(PREVIOUS_SITEMAP)
