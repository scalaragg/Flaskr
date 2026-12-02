import sqlite3
from datetime import datetime

import click
from flask import current_app, g


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')

    return g.db


def close_db(e=None):
    db = g.pop('db', None)

    if db is not None:
        db.close()


def init_db():
    db = get_db()

    with current_app.open_resource('schema.sql') as f:
        db.executescript(f.read().decode('utf8'))


@click.command('init-db')
def init_db_command():
    """Clear the existing data and create new tables."""
    init_db()
    click.echo('Initialized the database.')


sqlite3.register_converter(
    "timestamp", lambda v: datetime.fromisoformat(v.decode())
)


def migrate_db():
    """Update an existing Flaskr database for the tag assignment task."""
    db = get_db()

    # Existing projects may still have the old comma-separated post.tags column.
    post_columns = {
        row['name']
        for row in db.execute('PRAGMA table_info(post)').fetchall()
    }

    db.execute('''
        CREATE TABLE IF NOT EXISTS tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS post_tags (
            post_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, tag_id),
            FOREIGN KEY (post_id) REFERENCES post (id) ON DELETE CASCADE,
            FOREIGN KEY (tag_id) REFERENCES tags (id) ON DELETE CASCADE
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS likes (
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, user_id),
            FOREIGN KEY (post_id) REFERENCES post (id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES user (id) ON DELETE CASCADE
        )
    ''')

    # Required starter tags: they exist in the DB before the user creates a post.
    for name in ('python', 'flask', 'sqlite', 'web', 'backend'):
        db.execute('INSERT OR IGNORE INTO tags (name) VALUES (?)', (name,))

    # Convert the old "post.tags = 'python, flask'" format if it exists.
    if 'tags' in post_columns:
        old_posts = db.execute(
            'SELECT id, tags FROM post WHERE tags IS NOT NULL AND TRIM(tags) != ""'
        ).fetchall()

        for post in old_posts:
            for raw_tag in post['tags'].split(','):
                name = raw_tag.strip()
                if not name:
                    continue

                db.execute(
                    'INSERT OR IGNORE INTO tags (name) VALUES (?)',
                    (name,)
                )
                tag = db.execute(
                    'SELECT id FROM tags WHERE name = ?',
                    (name,)
                ).fetchone()
                db.execute(
                    'INSERT OR IGNORE INTO post_tags (post_id, tag_id) VALUES (?, ?)',
                    (post['id'], tag['id'])
                )

    db.commit()


@click.command('migrate-db')
def migrate_db_command():
    """Update an existing database without deleting users and posts."""
    migrate_db()
    click.echo('Database migrated. Tags and post_tags are ready.')


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(migrate_db_command)
