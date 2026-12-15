PYTHON ?= python3

.PHONY: check check-data fetch-course inspect-course fetch-reference inspect-reference test-preprocessing preprocess-course preprocess-binghamton preprocess-arctic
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
test-preprocessing:
	$(PYTHON) -m unittest discover -s tests -v
preprocess-course:
	$(PYTHON) -m src.preprocessing.preprocess_course
preprocess-binghamton:
	$(PYTHON) -m src.preprocessing.preprocess_supplementary --source binghamton
preprocess-arctic:
	$(PYTHON) -m src.preprocessing.preprocess_supplementary --source arctic
