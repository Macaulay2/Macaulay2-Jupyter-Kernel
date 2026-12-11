FROM quay.io/jupyter/base-notebook

# install M2
USER root
RUN apt-get update && apt-get install -y software-properties-common
RUN add-apt-repository ppa:macaulay2/macaulay2
RUN apt-get install -y macaulay2

# let jupyterlab-lsp open M2's library files through .lsp_symlink
RUN echo "c.ContentsManager.allow_hidden = True" >> \
    /etc/jupyter/jupyter_server_config.py

# install m2jk and jupyterlab-lsp, and copy examples
USER ${NB_UID}
COPY --chown=${NB_UID}:${NB_GID} . /tmp/m2jk
RUN python3 -m pip install /tmp/m2jk jupyterlab-lsp && rm -rf /tmp/m2jk
RUN python3 -m m2_kernel install --user
RUN ln -s / .lsp_symlink
COPY --chown=${NB_UID}:${NB_GID} demo/test.ipynb demo/demo.ipynb ./
