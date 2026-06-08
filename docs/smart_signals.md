# Smart signal-control policies (TT-70 / TT-74)

The SignalPolicy library exposes four adaptive controllers on top of the
fixed-time baseline. All are pure-Python (no SUMO/TraCI imports) and
share the `decide(predictions, queues, flows, current_phase, phase_elapsed_s, tls_id)`
contract.

## MaxPressure (`max-pressure`)

Varaiya 2013. At each tick the controller computes a *pressure* score
for every candidate phase from the difference between served-approach
queues and crossing-approach queues, then picks the highest. Switches
are gated by `min_green_s` and a pressure deadband so the controller
doesn't thrash on near-symmetric load. Shines on bursty asymmetric
demand; ignores the future.

## Predictive MaxPressure (`predictive-max-pressure`)

Same pressure formulation, but the per-approach demand is a blend of
current queue and the 15-min upstream forecast:
`alpha * queue + (1 - alpha) * prediction`. With `alpha = 1` it
degenerates to plain MaxPressure; with `alpha = 0` it is a pure
prediction scheduler. The default `alpha = 0.4` lets the controller
pre-empt the next surge a few decision ticks before vehicles actually
stack up at the stop line. A `prediction_floor` zeroes out noisy
sub-threshold forecasts on quiet approaches. Shines when the forecast
horizon is reliable and demand is non-stationary (rush-hour ramp-ups).

## Proportional (`proportional`)

Allocates the fixed cycle length to each phase in proportion to its
share of predicted demand, clamped between `min_green_s` and
`max_green_s`. Falls back to an even split when predictions are
missing. Easy to tune, behaves predictably; weaker on sharp transients
because the cycle length is fixed.

## Self-Organizing Traffic Lights (`sotl`)

Gershenson 2005. Accumulates a single scalar counter of off-phase
queue vehicles each tick. Switches the moment the counter exceeds
`theta` *and* the current phase has had at least `min_green_s` of
green; the counter then resets. Parameter-light, queue-only, robust;
the easiest policy to explain in a demo and a strong baseline against
which prediction-driven gains can be measured.
