all:

push: # build
	docker tag testok dtorrance/m2jk
	docker push dtorrance/m2jk

run: # build
	docker run -p 10000:8888 testok

build:
	cp ../demo/test.ipynb .
	cp ../demo/demo.ipynb .
	docker build --tag testok . --no-cache
