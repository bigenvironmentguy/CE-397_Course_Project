# ANDES CSV Simulation Result

ANDES 2.0.0 was run with static and dynamic inputs reconstructed from the CSV package.

## Full model audit

- 2,000 buses, 544 static generators, and 3,220 branches imported.
- All 1,739 dynamic records imported: 435 machines, 435 exciters, 435 governors, and 434 stabilizers.
- AC power flow converged in 3 iterations.
- Full dynamic initialization failed in legacy excitation-control initialization with non-finite values. No controller record was silently removed or changed in this test.

## Machine-only diagnostic

Because the complete controller set did not initialize, a separate diagnostic retained all 435 synchronous machines and explicitly omitted 1,304 controller records.

- The 5-second no-disturbance run completed at exactly 60 Hz with bus voltages from 0.970559 to 1.040000 p.u.
- WADSWORTH 4 (bus 7099, unit 1, initial output 1,354.3 MW) was tripped at 1.0 second.
- The trip run completed to 10.0 seconds. Remaining-machine center-of-inertia frequency reached 57.729280 Hz at the end.
- Post-trip bus voltages ranged from 0.924283 to 1.113136 p.u.

The machine-only trajectory is a diagnostic, not a validated full-control transient-stability result. It has no governor response, exciter response, or stabilizer response.

## Key files

- `andes_simulation_audit.json`: complete machine-readable audit.
- `andes_model_mapping.csv`: source-to-ANDES model mappings.
- `full_model_check.json`: full import, AC power flow, and initialization status.
- `machine_only_5s_no_disturbance.csv`: equilibrium time series.
- `machine_only_wadsworth_trip_timeseries.csv`: generator-trip time series.
- `16_reproducible_runner.log`: full console log.
