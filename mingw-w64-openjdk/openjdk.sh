# Configure JAVA_HOME and PATH
export JAVA_HOME="$(cygpath -m "${MINGW_PREFIX}/lib/jvm/java-openjdk")"
export PATH="${MINGW_PREFIX}/lib/jvm/java-openjdk/bin:${MINGW_PREFIX}/lib/jvm/java-openjdk/bin/server:${PATH}"
