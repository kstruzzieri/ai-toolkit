def average(numbers):
    # Bug: ZeroDivisionError on empty input; no validation.
    return sum(numbers) / len(numbers)
