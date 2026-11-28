import sqlite3

from flask import (
    Blueprint, flash, g, redirect, render_template, request, url_for
)
from werkzeug.exceptions import abort

from flaskr.auth import login_required
from flaskr.db import get_db

bp = Blueprint('blog', __name__)


def normalize_tags(value):
    tags = []
    for tag in (value or '').split(','):
        tag = tag.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return ', '.join(tags)


@bp.route('/')
def index():
    db = get_db()
    q = request.args.get('q', '').strip()
    sort = request.args.get('sort', 'new')

    query = (
        'SELECT p.id, title, body, tags, created, author_id, username, '
        '(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count '
        'FROM post p JOIN user u ON p.author_id = u.id '
    )
    params = []

    if q:
        query += 'WHERE p.title LIKE ? '
        params.append(f'%{q}%')

    query += 'ORDER BY created ASC' if sort == 'old' else 'ORDER BY created DESC'

    posts = db.execute(query, params).fetchall()
    return render_template('blog/index.html', posts=posts, q=q, sort=sort)


@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        tags = normalize_tags(request.form.get('tags', ''))
        error = None

        if not title:
            error = 'Title is required.'

        if error is not None:
            flash(error, 'error')
        else:
            db = get_db()
            try:
                db.execute(
                    'INSERT INTO post (title, body, tags, author_id) '
                    'VALUES (?, ?, ?, ?)',
                    (title, body, tags, g.user['id'])
                )
                db.commit()
            except sqlite3.Error:
                flash('Не удалось сохранить пост.', 'error')
                return redirect(url_for('blog.create'))
            return redirect(url_for('blog.index'))

    return render_template('blog/create.html')


def get_post(id, check_author=True):
    post = get_db().execute(
        'SELECT p.id, title, body, tags, created, author_id, username '
        'FROM post p JOIN user u ON p.author_id = u.id '
        'WHERE p.id = ?',
        (id,)
    ).fetchone()

    if post is None:
        abort(404, f"Post id {id} doesn't exist.")

    if check_author and post['author_id'] != g.user['id']:
        abort(403)

    return post


@bp.route('/<int:id>/update', methods=('GET', 'POST'))
@login_required
def update(id):
    post = get_post(id)

    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        tags = normalize_tags(request.form.get('tags', ''))
        error = None

        if not title:
            error = 'Title is required.'

        if error is not None:
            flash(error, 'error')
        else:
            db = get_db()
            try:
                db.execute(
                    'UPDATE post SET title = ?, body = ?, tags = ? WHERE id = ?',
                    (title, body, tags, id)
                )
                db.commit()
            except sqlite3.Error:
                flash('Не удалось сохранить изменения.', 'error')
                return redirect(url_for('blog.update', id=id))
            return redirect(url_for('blog.index'))

    return render_template('blog/update.html', post=post)


@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete(id):
    get_post(id)
    db = get_db()
    db.execute('DELETE FROM post WHERE id = ?', (id,))
    db.commit()
    return redirect(url_for('blog.index'))


@bp.route('/<int:id>/like', methods=('POST',))
@login_required
def like(id):
    db = get_db()
    post = db.execute('SELECT id FROM post WHERE id = ?', (id,)).fetchone()

    if post is None:
        abort(404, f"Post id {id} doesn't exist.")

    existing = db.execute(
        'SELECT 1 FROM likes WHERE post_id = ? AND user_id = ?',
        (id, g.user['id'])
    ).fetchone()

    if existing is None:
        db.execute(
            'INSERT OR IGNORE INTO likes (post_id, user_id) VALUES (?, ?)',
            (id, g.user['id'])
        )
    else:
        db.execute(
            'DELETE FROM likes WHERE post_id = ? AND user_id = ?',
            (id, g.user['id'])
        )

    db.commit()
    return redirect(url_for('blog.index', q=request.args.get('q', ''), sort=request.args.get('sort', 'new')))


@bp.route('/user/<int:id>')
def user(id):
    db = get_db()
    profile = db.execute(
        'SELECT id, username FROM user WHERE id = ?', (id,)
    ).fetchone()

    if profile is None:
        abort(404, f"User id {id} doesn't exist.")

    posts = db.execute(
        'SELECT p.id, p.title, p.body, p.tags, p.created, p.author_id, '
        '(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count '
        'FROM post p WHERE p.author_id = ? ORDER BY p.created DESC',
        (id,)
    ).fetchall()

    return render_template('blog/user.html', profile=profile, posts=posts)
