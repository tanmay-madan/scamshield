.PHONY: install data train test run docker challenge

install:   ## install everything
	pip install -r requirements-dev.txt

data:      ## build the synthetic Indian dataset
	python data/generate_india.py --n 9000

train: data  ## train, compare models, write reports/
	PYTHONPATH=src python -m scamshield.train

test:      ## run the test suite
	python -m pytest -q

run:       ## start the app on http://localhost:8000
	PYTHONPATH=src uvicorn scamshield.api:app --reload --app-dir src

docker:    ## build and run in Docker on http://localhost:7860
	docker build -t scamshield . && docker run --rm -p 7860:7860 scamshield

challenge: ## score the trained model on the hand-written challenge set
	PYTHONPATH=src python scripts/eval_challenge.py
