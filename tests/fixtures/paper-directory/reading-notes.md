# Sparse reviews project • lab meeting notes

**Question:** Does dropout still help when the optimizer already takes larger
steps on infrequent features? Try a small hidden layer on bag-of-words reviews.

- Srivastava et al. (2014), [Dropout](dropout.pdf). Different examples see
  different subnetworks during training. Check that evaluation disables the
  random mask and scales activations consistently.
- Duchi, Hazan & Singer (2011), [AdaGrad](adagrad.pdf). The diagonal variant
  accumulates squared gradients per coordinate. Plot effective step size
  against token count. Rare words could also be spelling errors.
- Bergstra & Bengio (2012), [Random search](references/optimization/random-search.pdf).
  Sample initial learning rates on a logarithmic scale. Match trial counts
  across the four conditions.
- Pedregosa et al. (2011), [Scikit-learn](references/software/scikit-learn.pdf).
  Use its vectorizer inside each split to keep vocabulary fitting local.

## Friday

The two exports in downloads/ are synthetic dashboard examples for the draft.
All values are invented, including the dataset names. The paper names identify
the methods only. Pair seed IDs before averaging and check the direction of
the metric (accuracy up, loss down). Replace both tables before submission.

## Original PDFs from JMLR

- https://www.jmlr.org/papers/volume15/srivastava14a/srivastava14a.pdf
- https://www.jmlr.org/papers/volume12/duchi11a/duchi11a.pdf
- https://www.jmlr.org/papers/volume13/bergstra12a/bergstra12a.pdf
- https://www.jmlr.org/papers/volume12/pedregosa11a/pedregosa11a.pdf
