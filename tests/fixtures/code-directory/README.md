# Bench experiment • Cooling curves

How much accuracy do we gain by allowing the cooling rate to vary over time?

Eight synthetic batches cool toward a room temperature of 21 °C. We record
each batch every three minutes for an hour. Six complete batches go into
training and two into testing to avoid sharing a batch across splits.

Run `python3 src/fit.py` from this directory with PyTorch 2.6 on CPU.
The script fits least squares models to the supplied CSVs, saves both
checkpoints and scores their predictions in `results/evaluation.csv`.
Each checkpoint contains a degree and a weight vector in ascending powers
of elapsed hours, starting with the intercept.

The quadratic fit cuts the held-out mean absolute error from 4.625 °C to
1.217 °C. Before using it for longer runs, check when the fitted curve
starts to turn upward. Try an exponential decay model in the next trial.
