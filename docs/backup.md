# Backups, and worlds that travel

Everything is in one PostgreSQL database, in a Docker volume called `elsewhere_archive`. **`docker compose down -v` or deleting that volume
deletes every world.** A backup is an ordinary file that needs neither Docker nor PostgreSQL to be kept.

## Backups

*Settings, Archive, Make a backup.* It is read back and checked as soon as it is made. One is also made by itself once a week if there is anything to lose, and
before a new version changes the archive; the last five of those are kept. They are in the folder `backups`. **They are on the same disk as the archive**, so copy
one somewhere else now and then.

A backup has everything: worlds, pages with all editions, people, letters, history, bookmarks, the journal. It does not have the settings, which are about a computer,
or your open tabs, which the browser keeps.

## Putting one back

*Put it back*, then once more to be sure. What happens:

1. The backup is put into a new database of its own and checked: every row against its checksum, every reference, the past of every world against itself, all pages washed again.
2. Only if all of that holds does it take the place of the archive. The archive as it was is **set aside, not deleted**.
3. If anything is wrong, nothing has changed.

What was set aside is listed below the backups, and can be discarded there. To bring one back by hand, close ELSEWHERE and rename the databases:

```sh
docker compose up -d archive
docker compose exec archive psql -U elsewhere -d postgres -c "ALTER DATABASE elsewhere RENAME TO elsewhere_other" -c "ALTER DATABASE elsewhere_before_20261225134500 RENAME TO elsewhere"
```

Backups of an older version can be put back by a newer one, not the other way round.

## One world

*Pack it* makes a file with one world: its pages, people, past, and **the letters you wrote there and what they remember of you**. Think of that before you give it away.
Nothing about other worlds or mysteries is in it.

*Take in a world somebody packed* adds one. It is refused if that world is here already, if another is at its place, or if anything in the file is not
what ELSEWHERE would have written. It arrives sealed. See [security.md](security.md) for what is checked.

## The format

A ZIP file ending in `.elsewhere`, with `manifest.json` (format, version, migrations, and the number of rows, columns and SHA-256 of each table) and one `.jsonl` file for each table, a row to a line.
