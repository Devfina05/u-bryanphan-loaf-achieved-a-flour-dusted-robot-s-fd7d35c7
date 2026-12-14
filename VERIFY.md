# Verify

Re-ran the entry program twice from the entry commit
(dec148c3c591a4f56f57054f638fff18762b6254):

    MAKEFUN_OUTPUT_DIR=../preview  python3 main.py --verify
    MAKEFUN_OUTPUT_DIR=../preview2 python3 main.py --verify

Both runs wrote a 1024x1024 PNG of 71,858 bytes (gate: at most
1,048,576 bytes), byte-identical:

    9df18756a38799d266155a3c3394d9b04f415f491c94a299e72c3854e4bee6e2  entry.png

Entry files unchanged in this commit (sha256):

    a8eef12409f28f26cc8c0e5e5c8c2d3f7da89a1461abf669699f29a78c33c92f  main.py
    4acb263828780801ce5f98d02e89c392ca724e2fade6cc27fec25baf275d3432  README.md

The render was viewed at full size and revised once for charm and
thumbnail readability: the loaf was domed and given a diagonal scored
slash, hard-edged glow/puff/vignette ellipses that read as bubbles and
arcs were removed, and flour dusting was thinned so it reads as dust
rather than spots. Runtime is a few seconds of CPU, well inside the
60s wall budget.
