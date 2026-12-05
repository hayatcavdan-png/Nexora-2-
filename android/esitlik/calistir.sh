#!/usr/bin/env bash
# Kotlin NexoraModel ↔ Python model_paketi tahmin eşitliği (Android SDK gerekmez; JDK 17 + Maven Central).
# Kullanım: PY=<ML kütüphaneli python> bash android/esitlik/calistir.sh
set -euo pipefail
B="$(cd "$(dirname "$0")" && pwd)"; W="${TMPDIR:-/tmp}/nexora_kt_esitlik"; L="$W/lib"; mkdir -p "$L" "$W/veri" "$W/out"
M=https://repo1.maven.org/maven2
for a in org/jetbrains/kotlin/kotlin-compiler-embeddable/1.9.24/kotlin-compiler-embeddable-1.9.24.jar \
         org/jetbrains/kotlin/kotlin-stdlib/1.9.24/kotlin-stdlib-1.9.24.jar org/jetbrains/kotlin/kotlin-script-runtime/1.9.24/kotlin-script-runtime-1.9.24.jar \
         org/jetbrains/kotlin/kotlin-reflect/1.6.10/kotlin-reflect-1.6.10.jar org/jetbrains/kotlin/kotlin-daemon-embeddable/1.9.24/kotlin-daemon-embeddable-1.9.24.jar \
         org/jetbrains/intellij/deps/trove4j/1.0.20200330/trove4j-1.0.20200330.jar org/jetbrains/annotations/13.0/annotations-13.0.jar \
         org/jetbrains/kotlinx/kotlinx-coroutines-core-jvm/1.6.4/kotlinx-coroutines-core-jvm-1.6.4.jar org/json/json/20240303/json-20240303.jar; do
  [ -f "$L/$(basename $a)" ] || curl -sfo "$L/$(basename $a)" "$M/$a"
done
"${PY:-python3}" -W ignore "$B/uret.py" "$W/veri"
CP=$(ls "$L"/*.jar | grep -v json- | tr '\n' ':')
java -cp "$CP" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-reflect -jvm-target 17 -cp "$L/json-20240303.jar:$L/kotlin-stdlib-1.9.24.jar" \
     -d "$W/out" "$B/../app/src/main/java/com/nexora/app/NexoraModel.kt" "$B/Esitlik.kt"
java -Dfile.encoding=UTF-8 -cp "$W/out:$L/json-20240303.jar:$L/kotlin-stdlib-1.9.24.jar" EsitlikKt "$W/veri"
