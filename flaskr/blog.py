import sqlite3

from flask import (
    Blueprint, flash, g, redirect, render_template, request, url_for
)
from werkzeug.exceptions import abort

from flaskr.auth import login_required
from flaskr.db import get_db

bp = Blueprint('blog', __name__)


def get_available_tags():
    return get_db().execute(
        'SELECT id, name FROM tags ORDER BY name'
    ).fetchall()


def get_selected_tag_ids():
    selected = []
    for value in request.form.getlist('tags'):
        try:
            selected.append(int(value))
        except ValueError:
            continue
    return selected


def save_post_tags(db, post_id, tag_ids):
    db.execute('DELETE FROM post_tags WHERE post_id = ?', (post_id,))
    for tag_id in tag_ids:
        db.execute(
            'INSERT OR IGNORE INTO post_tags (post_id, tag_id) VALUES (?, ?)',
            (post_id, tag_id)
        )


@bp.route('/')
def index():
    db = get_db()
    q = request.args.get('q', '').strip()
    sort = request.args.get('sort', 'new')

    query = (
        'SELECT p.id, p.title, p.body, p.created, p.author_id, u.username, '
        '(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, '
        "GROUP_CONCAT(t.name, ', ') AS tag_names "
        'FROM post p '
        'JOIN user u ON p.author_id = u.id '
        'LEFT JOIN post_tags pt ON p.id = pt.post_id '
        'LEFT JOIN tags t ON pt.tag_id = t.id '
    )
    params = []

    if q:
        query += 'WHERE p.title LIKE ? '
        params.append(f'%{q}%')

    query += 'GROUP BY p.id '
    query += 'ORDER BY p.created ASC' if sort == 'old' else 'ORDER BY p.created DESC'

    posts = db.execute(query, params).fetchall()
    return render_template('blog/index.html', posts=posts, q=q, sort=sort)


@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    db = get_db()
    available_tags = get_available_tags()

    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        tag_ids = get_selected_tag_ids()
        error = None

        if not title:
            error = 'Title is required.'

        if error is not None:
            flash(error, 'error')
        else:
            try:
                cursor = db.execute(
                    'INSERT INTO post (title, body, author_id) VALUES (?, ?, ?)',
                    (title, body, g.user['id'])
                )
                save_post_tags(db, cursor.lastrowid, tag_ids)
                db.commit()
            except sqlite3.Error:
                db.rollback()
                flash('Не удалось сохранить пост.', 'error')
                return redirect(url_for('blog.create'))
            return redirect(url_for('blog.index'))

    return render_template(
        'blog/create.html',
        tags=available_tags,
        selected_tags=get_selected_tag_ids() if request.method == 'POST' else []
    )


def get_post(id, check_author=True):
    post = get_db().execute(
        "SELECT p.id, p.title, p.body, p.created, p.author_id, u.username, "
        "GROUP_CONCAT(t.name, ', ') AS tag_names "
        'FROM post p '
        'JOIN user u ON p.author_id = u.id '
        'LEFT JOIN post_tags pt ON p.id = pt.post_id '
        'LEFT JOIN tags t ON pt.tag_id = t.id '
        'WHERE p.id = ? '
        'GROUP BY p.id',
        (id,)
    ).fetchone()

    if post is None:
        abort(404, f"Post id {id} doesn't exist.")

    if check_author and post['author_id'] != g.user['id']:
        abort(403)

    return post


def get_post_tag_ids(post_id):
    rows = get_db().execute(
        'SELECT tag_id FROM post_tags WHERE post_id = ?',
        (post_id,)
    ).fetchall()
    return [row['tag_id'] for row in rows]


@bp.route('/<int:id>/update', methods=('GET', 'POST'))
@login_required
def update(id):
    post = get_post(id)
    db = get_db()
    available_tags = get_available_tags()

    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        tag_ids = get_selected_tag_ids()
        error = None

        if not title:
            error = 'Title is required.'

        if error is not None:
            flash(error, 'error')
        else:
            try:
                db.execute(
                    'UPDATE post SET title = ?, body = ? WHERE id = ?',
                    (title, body, id)
                )
                save_post_tags(db, id, tag_ids)
                db.commit()
            except sqlite3.Error:
                db.rollback()
                flash('Не удалось сохранить изменения.', 'error')
                return redirect(url_for('blog.update', id=id))
            return redirect(url_for('blog.index'))

    selected_tags = (
        get_selected_tag_ids()
        if request.method == 'POST'
        else get_post_tag_ids(id)
    )

    return render_template(
        'blog/update.html',
        post=post,
        tags=available_tags,
        selected_tags=selected_tags
    )


@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete(id):
    get_post(id)
    db = get_db()
    db.execute('DELETE FROM post_tags WHERE post_id = ?', (id,))
    db.execute('DELETE FROM likes WHERE post_id = ?', (id,))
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
    return redirect(url_for(
        'blog.index',
        q=request.args.get('q', ''),
        sort=request.args.get('sort', 'new')
    ))


@bp.route('/user/<int:id>')
def user(id):
    db = get_db()
    profile = db.execute(
        'SELECT id, username FROM user WHERE id = ?', (id,)
    ).fetchone()

    if profile is None:
        abort(404, f"User id {id} doesn't exist.")

    posts = db.execute(
        "SELECT p.id, p.title, p.body, p.created, p.author_id, "
        "(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, "
        "GROUP_CONCAT(t.name, ', ') AS tag_names "
        'FROM post p '
        'LEFT JOIN post_tags pt ON p.id = pt.post_id '
        'LEFT JOIN tags t ON pt.tag_id = t.id '
        'WHERE p.author_id = ? '
        'GROUP BY p.id '
        'ORDER BY p.created DESC',
        (id,)
    ).fetchall()

    return render_template('blog/user.html', profile=profile, posts=posts)
