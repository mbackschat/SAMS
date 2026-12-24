FROM python:3.12-bookworm
ADD t3.tar.gz /opt/t3/
RUN find /opt/t3 -type f -name t3 -print -exec ln -s {} /usr/local/bin/t3 \; && test -x /usr/local/bin/t3
WORKDIR /trial
COPY README.md LICENSE CLAUDE.md ./
COPY scripts scripts
COPY docs docs
COPY plugins/sams plugins/sams
COPY integrations integrations
COPY tests tests
ENV HOME=/tmp/user PYTHONDONTWRITEBYTECODE=1 T3CODE_HOME=/tmp/user/t3
USER 10001:10001
CMD ["nice","-n","10","python3","-u","tests/t3/run.py"]
