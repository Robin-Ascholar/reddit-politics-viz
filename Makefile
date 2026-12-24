PYTHON ?= python3

.PHONY: check check-data restore-data fetch-course inspect-course fetch-reference inspect-reference test-preprocessing preprocess-course preprocess-binghamton preprocess-arctic preprocess-all validate-preprocessing report-preprocessing
check:
	$(PYTHON) scripts/check_repository.py
check-data:
	$(PYTHON) scripts/check_repository.py --require-data
restore-data:
	$(PYTHON) scripts/download_release_data.py --dataset all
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
	$(PYTHON) -m src.preprocessing.preprocess_course --sample-per-community 500 --seed 42
preprocess-binghamton:
	$(PYTHON) -m src.preprocessing.preprocess_supplementary --source binghamton
preprocess-arctic:
	$(PYTHON) -m src.preprocessing.preprocess_supplementary --source arctic
preprocess-all: preprocess-course preprocess-binghamton preprocess-arctic
	$(MAKE) report-preprocessing PYTHON="$(PYTHON)"
validate-preprocessing:
	$(PYTHON) -m src.preprocessing.validate_processed data/processed/course/reddit_ideology_v1 --verify-inputs
	$(PYTHON) -m src.preprocessing.validate_processed data/processed/supplementary/binghamton_2024_election --verify-inputs
	$(PYTHON) -m src.preprocessing.validate_processed data/processed/supplementary/arctic_shift_probes --verify-inputs
report-preprocessing:
	$(PYTHON) -m src.preprocessing.report_quality data/processed/course/reddit_ideology_v1 --output reports/课程预处理质量报告.md
	$(PYTHON) -m src.preprocessing.report_quality data/processed/supplementary/binghamton_2024_election --output reports/2024补充预处理质量报告.md
	$(PYTHON) -m src.preprocessing.report_quality data/processed/supplementary/arctic_shift_probes --output reports/存档样本预处理质量报告.md

.PHONY: prepare-analysis exploratory-analysis verify-handoff package-handoff
prepare-analysis:
	$(PYTHON) -m src.preprocessing.prepare_analysis --source all
exploratory-analysis:
	$(PYTHON) -m src.analysis.exploratory
verify-handoff:
	$(PYTHON) -m src.analysis.verify_handoff
package-handoff:
	$(PYTHON) -m src.preprocessing.package_handoff --source all
