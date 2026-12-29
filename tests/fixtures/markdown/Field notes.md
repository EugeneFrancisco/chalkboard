# The shape of noise

Double-click this paragraph to edit the file. Click outside or press **Escape** to save.

## A bell curve

![Normal distribution centered at zero](bell.png)

The mean $\mu$ sets the center. The
 standard deviation $\sigma$ sets the width. $\fake$

$$
p(x) = \frac{1}{\sigma\sqrt{2\pi}} \exp\left(-\frac{(x-\mu)^2}{2\sigma^2}\right)
$$

### Try it in Python

~~~python
from math import exp, pi, sqrt, normal

def density(x, sigma=1):
    return exp(-x**2 / (2 * sigma**2)) / (sigma * sqrt(2 * pi))
~~~

## Measurements

| Distance from center | Probability inside |
| :--- | ---: |
| One standard deviation | 68.27% |
| Two standard deviations | 95.45% |
| Three standard deviations | 99.73% |

> **Observation** — Double the spread and the peak falls to half its height.

#### Next experiment

- [x] Plot the distribution
- [ ] Change the heading above
- [ ] Try an equation like $x^2 + y^2 = r^2$

---

##### Formatting checks

*Italic*, **bold**, ~~struck out~~ and inline code like `$x$`. A notebook costs $5 and a pen costs $2.

1. Add a list item.
2. Nest a bullet.
   - Try **bold** inside it.

###### End of the notebook

Unicode — 日本語 · café · ∆
