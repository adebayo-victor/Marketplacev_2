from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app import db
from app.models import BlogFront, Post

blog_bp = Blueprint('blog', __name__)

@blog_bp.route('/discover')
def discover():
    # Fetch all blog fronts to show on the discover page
    blogs = BlogFront.query.order_by(BlogFront.created_at.desc()).all()
    return render_template('blog/discover.html', blogs=blogs)

@blog_bp.route('/blog/create', methods=['GET', 'POST'])
@login_required
def create_blog_front():
    # If they already have one, redirect to it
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

        # Check if slug is taken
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

@blog_bp.route('/blog/<slug>')
def view_blog(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    posts = blog.posts.filter_by(visibility='public').order_by(Post.created_at.desc()).all()
    return render_template('blog/view.html', blog=blog, posts=posts)
