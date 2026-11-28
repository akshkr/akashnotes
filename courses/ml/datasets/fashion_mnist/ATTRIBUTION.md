# Fashion-MNIST: attribution

- **Dataset:** Fashion-MNIST, by Zalando Research (Han Xiao, Kashif Rasul, Roland Vollgraf)
- **Source:** https://github.com/zalandoresearch/fashion-mnist
- **Licence:** MIT (see `LICENSE`, copied unmodified from the repository)
- **Changes:** `fashion_mnist_slice.npz` is a class-balanced random slice (seed 42): 600 training and 100 test
  images per class, from the official train and test files. The full files (`full/*.gz`, 70,000 images) are
  kept locally and not committed; lessons use the slice unless run with `--full`.
- **Cite as:** Xiao, H., Rasul, K., and Vollgraf, R. "Fashion-MNIST: a Novel Image Dataset for Benchmarking
  Machine Learning Algorithms." arXiv:1708.07747 (2017).
