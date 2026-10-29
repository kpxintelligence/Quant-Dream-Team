ARG API_IMAGE
FROM ${API_IMAGE}
COPY patch_runtime.py /tmp/qdt_patch_runtime.py
RUN python /tmp/qdt_patch_runtime.py && rm /tmp/qdt_patch_runtime.py
