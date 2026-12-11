sec(){ echo "=====SECTION $1"; }
sec gen; make -C sdk gen-code >/tmp/gen.log 2>&1; echo "RC_gen=$?"; tail -3 /tmp/gen.log
for d in dashboard ui; do
  ( cd $d
    sec $d-ci; npm ci >/tmp/ci.log 2>&1; echo "RC_${d}_ci=$?"
    sec $d-lint; npm run lint 2>&1 | tail -25; echo "RC_${d}_lint=${PIPESTATUS[0]}"
    sec $d-typecheck; npm run typecheck 2>&1 | tail -30; echo "RC_${d}_typecheck=${PIPESTATUS[0]}"
    sec $d-test; npm test 2>&1 | grep -vE '^\s*(✓|↓)|^$' | tail -70; echo "RC_${d}_test=${PIPESTATUS[0]}"
    sec $d-build; npm run build 2>&1 | tail -6; echo "RC_${d}_build=${PIPESTATUS[0]}" )
done
sec unit; python3 -I -m unittest discover -s test/unit 2>&1 | tail -40; echo "RC_unit=${PIPESTATUS[0]}"
sec sdktools; python3 -I -m unittest discover -s sdk/tools/tests 2>&1 | tail -15; echo "RC_sdktools=${PIPESTATUS[0]}"
sec check-stale; make -C sdk check-stale 2>&1 | tail -25; echo "RC_checkstale=${PIPESTATUS[0]}"
sec core; make -C core test 2>&1 | tail -40; echo "RC_core=${PIPESTATUS[0]}"
