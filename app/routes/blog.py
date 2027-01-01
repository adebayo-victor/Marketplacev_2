from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import BlogFront, Post

blog_bp = Blueprint('blog', __name__)

# -------------------------------------------------------------
# 🌐 DISCOVER (becomes /blog/discover via url_prefix)
# -------------------------------------------------------------
@blog_bp.route('/discover')
def discover():
    blogs = BlogFront.query.order_by(BlogFront.created_at.desc()).all()
    return render_template('blog/discover.html', blogs=blogs)

# -------------------------------------------------------------
# ✨ CREATE BLOG FRONT (becomes /blog/create)
# -------------------------------------------------------------
@blog_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_blog_front():
    if current_user.blog_front:
        return redirect(url_for('blog.view_blog', slug=current_user.blog_front.slug))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        slug = request.form.get('slug', '').strip().lower().replace(' ', '-')
        category = request.form.get('category', 'General').strip()
        bio = request.form.get('bio', '').strip()

        if not name or not slug:
            flash('Name and Username (slug) are required.', 'danger')
            return render_template('blog/create.html')

        if BlogFront.query.filter_by(slug=slug).first():
            flash('That username is already taken.', 'warning')
            return render_template('blog/create.html')

        new_blog = BlogFront(
            user_id=current_user.id,
            name=name,
            slug=slug,
            category=category,
            bio=bio
        )
        db.session.add(new_blog)
        db.session.commit()
        flash('🎉 Your Blog Front is live!', 'success')
        return redirect(url_for('blog.view_blog', slug=slug))

    return render_template('blog/create.html')

# -------------------------------------------------------------
# 👁️ VIEW BLOG PROFILE (becomes /blog/<slug>)
# -------------------------------------------------------------
@blog_bp.route('/<slug>')
def view_blog(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.is_authenticated and current_user.id == blog.user_id:
        posts = blog.posts.order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    else:
        posts = blog.posts.filter_by(visibility='public').order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    return render_template('blog/view.html', blog=blog, posts=posts)

# -------------------------------------------------------------
# 📝 CREATE POST (becomes /blog/<slug>/post/new)
# -------------------------------------------------------------
@blog_bp.route('/<slug>/post/new', methods=['GET', 'POST'])
@login_required
def create_post(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id:
        abort(403)

    if request.method == 'POST':
        post_type = request.form.get('post_type', 'short')
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        visibility = request.form.get('visibility', 'public')

        if post_type == 'article' and not title:
            flash('Articles must have a title.', 'danger')
            return render_template('blog/post_create.html', blog=blog)
        if not content:
            flash('Post content cannot be empty.', 'danger')
            return render_template('blog/post_create.html', blog=blog)

        new_post = Post(
            blog_front_id=blog.id,
            post_type=post_type,
            title=title if title else None,
            content=content,
            visibility=visibility
        )
        db.session.add(new_post)
        db.session.commit()
        flash('✨ Post published successfully!', 'success')
        return redirect(url_for('blog.view_blog', slug=blog.slug))

    return render_template('blog/post_create.html', blog=blog)
