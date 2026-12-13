PYTHON ?= python3

.PHONY: check check-data fetch-course inspect-course fetch-reference inspect-reference
check:
	$(PYTHON) scripts/check_repository.py
check-data:
	$(PYTHON) scripts/check_repository.py --require-data
fetch-course:
	$(PYTHON) src/collection/download_course.py
inspect-course:
	$(PYTHON) scripts/inspect_course.py
fetch-reference:
	$(PYTHON) src/collection/collect_supplementary.py
inspect-reference:
	$(PYTHON) scripts/inspect_supplementary.py
