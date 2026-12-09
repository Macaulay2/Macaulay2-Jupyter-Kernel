FROM quay.io/jupyter/base-notebook

# install M2
USER root
RUN apt-get update && apt-get install -y software-properties-common
RUN add-apt-repository ppa:macaulay2/macaulay2
RUN apt-get install -y macaulay2

# install m2jk and copy examples
USER ${NB_UID}
COPY --chown=${NB_UID}:${NB_GID} . /tmp/m2jk
RUN python3 -m pip install /tmp/m2jk && rm -rf /tmp/m2jk
RUN python3 -m m2_kernel install --user
COPY --chown=${NB_UID}:${NB_GID} demo/test.ipynb demo/demo.ipynb ./
