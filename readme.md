# bloggathon site

known problems with the site (that im not gonna fix):
- major xss in every post
- no script stripping
- every problem that comes from trusting the user with raw html and no sanitizing


feature list:
-  [X] flask backend w/ jinja2 temps
- [ ] Navigation routes to all pages
- CRUD Routes for:
    - [ ] blog posts
    - [ ] comments
    - [ ] users
- [X] comment field
- [ ] displaying comments alongside posts
- [X] Sign in / registration system
- [ ] logout button
- [ ] Relationships between tables as appropriate
- [ ] Tables for posts, comments, and users
- [ ] A Blog Post, consisting of at least a few paragraphs, about one of the following topics
Discussion of a third-party library you used to make the site, including implementation challenges and alternative options (other libraries, manual work involved in implementing the feature without a library, etc.) A personal reflection on your coding journey so far, and where you would like to go next. A guide on how to implement a library, feature, coding trick, etc.
- [ ] Extra modules (only **need** one):
    - [X] Authentication
    - [?] Analytics
    - [ ] Unit Testing