# FROST

**FROST** is an experimental, open-source programming language project focused on a long-term goal: combining high performance with strong memory safety in a language that can serve many kinds of software.

> Status: very early development. FROST is not yet production-ready, and no performance claims have been established.

## Project goals

- **Performance:** build toward efficient native compilation and measurable performance.
- **Memory safety:** make unsafe memory behavior difficult or impossible in ordinary code.
- **General purpose:** aim to support applications, tools, systems software, and more.
- **Cross-platform:** design the language and toolchain with multiple operating systems and architectures in mind.
- **Open development:** publish the design, implementation, tests, and discussions.

## Current status

The project is at the language-design and prototype stage. The first milestone is a small reference interpreter used to test FROST's syntax and semantics. It is not the final compiler.

See [SPEC.md](SPEC.md) for the draft language design and [ROADMAP.md](ROADMAP.md) for planned milestones.

## Try the prototype

The prototype currently requires Python 3. It is a development tool for experimenting with the language, not a production runtime.

```bash
python prototype/frost.py examples/hello.frost
```

## Contributing

FROST is being developed in the open. Early feedback on the language design, examples, tests, and documentation is welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The project is intended to be free and open source. The exact license has not yet been selected; do not assume that the code is licensed for reuse until a license file is added.
