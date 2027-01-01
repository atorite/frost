# One FROST Language, Many Kinds of Software

FROST is intended to be one general-purpose programming language. It will not split into separate "game languages", "web languages", or incompatible dialects.

## The shared foundation

Every FROST program uses the same:
- language syntax and grammar;
- type system and diagnostics;
- compiler front end and intermediate representation;
- core runtime and standard library;
- package and build conventions.

A programmer should be able to carry ordinary language knowledge from one kind of project to another without learning a different FROST dialect.

## How different kinds of software fit

Different environments need different capabilities. Those capabilities are provided as libraries and compiler/runtime integrations, not as separate languages.

- **Games:** graphics, audio, input, windowing, asset loading, and physics libraries.
- **Websites and services:** HTTP, networking, serialization, database clients, and browser-facing build/runtime support.
- **Desktop and mobile applications:** UI, accessibility, platform integration, and packaging libraries.
- **Systems tools:** operating-system APIs, filesystem, processes, concurrency, and native compilation.

These are not all implemented today. They are examples of libraries and platform targets that the same FROST language should eventually support.

## Compiler and runtime shape

The intended pipeline is:

1. Parse FROST source with one grammar.
2. Resolve names and check types with one semantic model.
3. Lower the program into a shared intermediate representation.
4. Optimize that representation without changing program meaning.
5. Select a supported output/runtime target for the requested platform.
6. Link the same FROST libraries and required platform integrations.

A target may have platform-specific implementation code, but it must preserve the language's documented semantics. Target-specific APIs should be clearly identified as library APIs, not syntax forks.

## Current implementation boundary

The current repository is an early prototype:
- a Python reference interpreter implements a growing language subset;
- a static checker and intermediate representation support compiler experiments;
- an experimental C11 backend handles a limited typed numeric/Boolean subset;
- the project generator creates a simple runnable source project.

There is not yet a complete native compiler, game engine, web runtime, GUI toolkit, or production package manager. The roadmap tracks those as future work. This document describes the architecture goal, not completed features.
