# Learn FROST

A short path from your first line to a useful program. FROST keeps its own brace-based structure; you do not need to learn a different language first.

## 1. Values and variables

A variable begins when you assign a value to it:

    name = "FROST"
    score = 42
    ready = true

    print(name)
    print(score)
    print(ready)

You can add a type when you want the checker to verify it:

    score: Int = 42
    title: Text = "First program"
    active: Bool = true

## 2. Decisions

Conditions must be Boolean. FROST does not guess whether a number or text value is true:

    score = 72
    if score >= 90 {
        print("Excellent")
    } elif score >= 60 {
        print("Passed")
    } else {
        print("Keep practising")
    }

## 3. Repetition

Use a for-loop to visit each value:

    tools = ["games", "websites", "apps"]
    for tool in tools {
        print(tool)
    }

Use while when a condition controls the loop:

    step = 0
    while step < 3 {
        print(step)
        step = step + 1
    }

Loops are bounded in this early prototype to protect against accidental endless execution.

## 4. Functions

Give a task a name and reuse it:

    fn double(value: Int) -> Int {
        return value * 2
    }
    result = double(21)
    print(result)

The def spelling is also accepted. Parameter and return types are optional, but explicit types let the checker catch more mistakes before execution.

## 5. Lists

Lists hold values of one compatible type:

    scores: List<Int> = [10, 20, 30]
    push(scores, 40)
    print(first(scores))
    print(last(scores))
    print(len(scores))
    print(contains(scores, 20))

Use slice, sorted, unique, reverse, and other collection helpers to work with values without writing the same loops repeatedly.

## 6. Text

    title = "FROST language"
    print(upper(title))
    print(replace(title, "language", "project"))
    words = split("red,blue,green", ",")
    print(join(words, " / "))

### Explicit conversions

Convert values when data crosses a boundary, such as reading a numeric value stored as text:

    raw_score = "87"
    score: Int = to_int(raw_score)
    ratio: Float = to_float("0.875")
    print("Score: " + to_text(score))
    print(to_text(ratio))

`to_int` accepts Int, Float, or base-10 Text and truncates Float values toward zero. `to_float` accepts numeric values or numeric Text and rejects non-finite results. `to_text` formats any FROST value as Text. Invalid input is reported instead of silently becoming zero. These are reference-interpreter features for now.

## 7. Ask the checker before running

Run:

    frost --check main.frost

The checker catches many type and name mistakes before the program executes. When it can locate the problem, it shows the source line and a caret. It may also suggest a likely spelling when a name is mistyped.

## 8. Check assumptions with assert

Use `assert` when a condition must be true for the program to continue:

    score = 42
    assert(score > 0)
    assert(score < 100, "score is outside the expected range")

The condition must be Bool. An optional message must be Text and is evaluated only if the assertion fails.

## 9. Make a project

Create a starter project:

    frost new my_first_project

Then enter its folder and run:

    frost main.frost

## Keep learning

- Full language guide: ../LANGUAGE_GUIDE.md
- Language specification: ../SPEC.md
- Runnable first program: ../examples/easy_start.frost

FROST is experimental. The reference interpreter supports more of the language than the native compiler today; check the status notes before relying on a feature in native builds.