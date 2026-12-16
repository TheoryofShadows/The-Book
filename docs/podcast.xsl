<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <xsl:output method="html" encoding="UTF-8" indent="no"/>
  <xsl:template match="/">
    <html lang="en">
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1"/>
        <title><xsl:value-of select="/rss/channel/title"/></title>
        <style>
          :root { color-scheme: dark; }
          body { margin: 0; padding: 1.4rem 1.1rem 4rem; background: #14121a; color: #ece3d3;
                 font: 1.05rem/1.45 Georgia, "Iowan Old Style", serif; }
          main { max-width: 38rem; margin: 0 auto; }
          h1 { font-weight: normal; font-size: 1.7rem; margin: 0 0 0.4rem; }
          .note { color: #aea5b1; margin: 0 0 1.4rem; }
          a { color: #e4c98a; text-decoration: none; }
          a:hover { text-decoration: underline; }
          ol { list-style: none; padding: 0; margin: 0; }
          li { padding: 0.7rem 0; border-top: 1px solid #2a2633; }
          time, .date { display: block; color: #8b8393; font: 0.82rem/1.3 ui-sans-serif, system-ui, sans-serif; margin-top: 0.15rem; }
        </style>
      </head>
      <body>
        <main>
          <h1><xsl:value-of select="/rss/channel/title"/></h1>
          <p class="note">Every chapter, read aloud, book by book, each book from its first chapter. Open a chapter here, or add this page's address in a podcast app.</p>
          <ol>
            <xsl:for-each select="/rss/channel/item">
              <li>
                <a>
                  <xsl:attribute name="href"><xsl:value-of select="link"/></xsl:attribute>
                  <xsl:value-of select="title"/>
                </a>
                <span class="date"><xsl:value-of select="pubDate"/></span>
              </li>
            </xsl:for-each>
          </ol>
        </main>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
