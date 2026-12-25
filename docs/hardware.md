# What it runs on

Measured on one laptop: Ryzen 5 5600H (6 cores), 16 GB, RTX 3050 with 4 GB, Windows 11. Everything else here is reasoned from that, and said to be.

| Computer | A new page | |
|---|---|---|
| Graphics card with 4 GB or more | about 20 s | measured. All of qwen3:4b fits, 3.1 GB of it on the card |
| Graphics card with 2 or 3 GB | one to two minutes | estimated. Part of the model is on the card |
| None that can help | about two minutes | measured with the card switched off |

- **Memory.** With the model loaded about 4.3 GB are set aside for ELSEWHERE, of which about 1 GB is really in use, and Docker's virtual machine takes about 1.5 GB more.
  8 GB is the least, and there little else should be open. When memory is short, ELSEWHERE writes nothing ahead and lets go of the model sooner. You can see that in *Settings, Condition*.
- **The page file counts.** Windows sets memory aside for the model even if it is on the card. If about 4.2 GB cannot be set aside, the processor does the work until they can.
- **Disk.** The model 2.5 GB, Docker's image of the database 0.7, packages 0.2. A world with everything in it is a few hundred KB.
- **AMD, Intel and Apple** graphics work as far as Ollama makes them work. ELSEWHERE cannot show how full they are, as it asks `nvidia-smi`.
- **Other models.** Any local one in Ollama can be chosen. Larger ones are several times slower if they do not fit: [measurements](benchmarks-01.5.md). Smaller ones break laws.
