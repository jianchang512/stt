ARG PYTHON_IMAGE=python:3.11-slim-bookworm
FROM $PYTHON_IMAGE

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=20 -o APT::Update::Error-Mode=any update \
    && apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=20 install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --user-group stt

WORKDIR /opt/stt
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir "pip>=25.2" \
    && python -m pip install --no-cache-dir --timeout 45 --resume-retries 6 -r requirements.txt \
    && python -m pip check

COPY start.py set.ini ./
COPY stslib/ stslib/
COPY templates/ templates/
COPY static/ static/
# Override the host defaults only in the image. Keep the host configuration intact.
RUN printf '\nweb_address=0.0.0.0:9977\nopen_browser=false\ndevtype=cpu\n' >> set.ini \
    && mkdir -p models static/tmp \
    && chown stt:stt . models static/tmp

USER stt
EXPOSE 9977
CMD ["python", "start.py"]
