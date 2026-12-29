# Signed data example

The [drift board](board.json) uses 147 synthetic wind-tunnel
measurements in [drift.csv](../../tests/fixtures/graphs/drift.csv). Three Swept-wing
observations have unusual drift values (−33, 29, 34). Compare the colored
scatterplot with the box plot and histogram. The function has its own domain.

From the repository root, create an isolated demo using the shared batch API:

```sh
workspace=$(mktemp -d)
cp tests/fixtures/graphs/drift.csv "$workspace/"
bin/chalkboard -C "$workspace" init
bin/chalkboard -C "$workspace" new drift --no-open
bin/chalkboard -C "$workspace" command --board drift @examples/drift/board.json
bin/chalkboard -C "$workspace" view drift
```
