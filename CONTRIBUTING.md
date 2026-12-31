# Contributing

Thank you for looking. Help is welcome from anyone, including first-time contributors. You don't need to know farming or dbt to start.

## Ways to help

- Pick an issue labelled [good first issue](https://github.com/akanksha-ghadage/mandi-price-tracker/labels/good%20first%20issue).
- Report a wrong price, a mandi in the wrong district or a renamed place.
- Check or improve crop and place names in Hindi, Marathi or another Indian language.

Comment on an issue before you start, so two people don't do the same work.

## Set up

Follow "Run it on your laptop" in the [README](README.md). The unit tests need no API key:

```bash
pip install -r requirements.txt
pytest -q
```

Loading prices needs a free data.gov.in key and only works from India. If you are elsewhere, choose an issue that doesn't need new data.

## Send a change

1. Fork the repository and make a branch.
2. Keep the change small and about one thing.
3. Run `pytest -q`. If you changed dbt models, run `python -m pipeline.dbt test` too.
4. Open a pull request that says what changed and how you checked it.

Never commit your `.env` file or an API key.

## Fixing a place name

Some districts and states were renamed. Add the old and new name to `dbt/seeds/district_name_map.csv` or `dbt/seeds/state_name_map.csv`, and link a source in the pull request.
