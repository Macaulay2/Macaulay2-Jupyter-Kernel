newPackage("JupyterKernel", PackageImports => {"Text"})

export {"changeJupyterMode"}

importFrom(Core, {
	"htmlFilename",
	"InputPrompt",
	"InputContinuationPrompt",
	"toURL"
	})

protect Jupyter

-- in case we try to reload this package:
path = append(path, currentFileDirectory)

jupyterMode = WebApp

ZZ#{Jupyter, InputPrompt} = ZZ#{Standard, InputPrompt}
-- should match continuation_prompt_regex passed to REPLWrapper
ZZ#{Jupyter, InputContinuationPrompt} = x -> "... : "

getMethod = symb -> x -> (lookup({jupyterMode, symb}, class x) ?? identity) x
Thing#{Jupyter, BeforePrint}  = getMethod BeforePrint
Thing#{Jupyter, NoPrint}      = getMethod NoPrint

-- Control characters for native text output (sent alongside HTML for text/plain MIME)
jupyterTextTag    = "\x1f" -- opens native text region
jupyterTextEndTag = "\x16" -- closes native text region

emitText = n -> << jupyterTextTag << concatenate between(newline, unstack n) << jupyterTextEndTag;

emitTextValue = x -> (
    if jupyterMode === Standard then return;
    oprompt := concatenate(interpreterDepth:"o", toString lineNumber, " = ");
    save := printWidth;
    if printWidth != 0 then printWidth = printWidth - #oprompt;
    n := net x;
    printWidth = save;
    -- Net | Net horizontally joins with proper row alignment, then flatten to string
    emitText((net oprompt) | n);
    )

emitTextAfter = (sym, x) -> (
    if jupyterMode === Standard then return;
    l := lookup(sym, class x);
    if l === null then return;
    s := l x;
    if s === null then return;
    oprompt := concatenate(interpreterDepth:"o", toString lineNumber, " : ");
    parts := select(toList deepSplice sequence s, p -> p =!= null);
    if #parts === 0 then return;
    n := horizontalJoin apply(parts, net);
    emitText((net oprompt) | n);
    )

Thing#{Jupyter, Print} = x -> (
    (getMethod Print) x;
    emitTextValue x;
    )
Nothing#{Jupyter, Print} = identity

Thing#{Jupyter, AfterPrint} = x -> (
    (getMethod AfterPrint) x;
    emitTextAfter(AfterPrint, x);
    )
Thing#{Jupyter, AfterNoPrint} = x -> (
    (getMethod AfterNoPrint) x;
    emitTextAfter(AfterNoPrint, x);
    )
Thing#{Jupyter, print} = x -> (
    if (f := lookup({jupyterMode, print}, class x)) =!= null
    then (
        f x;
        emitText net x)
    else << net x << endl;
    )

JupyterHidden = new Type of BasicList
JupyterHidden.AfterEval = x -> (lineNumber -= 1;)

changeJupyterMode = mode -> (
    jupyterMode = mode;
    new JupyterHidden)

topLevelMode = Jupyter

-- make links in help point to webpage
oldHtmlFilename = lookup(htmlFilename, DocumentTag)
htmlFilename DocumentTag := t -> (
    "https://www.macaulay2.com/doc/Macaulay2/",
    last oldHtmlFilename t)

oldToURL = lookup(toURL, String)
toURL String := url -> replace(
    "^(?:common/)?share/",
    "https://www.macaulay2.com/doc/Macaulay2/share/", oldToURL url)
packagesDirectory = realpath(prefixDirectory | currentLayout#"packages")
toURL FilePosition := p -> (
    file := p#0;
    -- startup.m2 is compiled into M2, so unless patched (as on Debian),
    -- its location is wherever M2 was built
    file = if match("/M2/Macaulay2/m2/startup\\.m2\\.in$", file)
    then "m2/startup.m2.in"
    else if match("^" | regexQuote packagesDirectory, file) then (
	file = substring(#packagesDirectory, file);
	-- in the source tree, Core is in m2/ and startup.m2 is generated
	if match("^Core/", file)
	then "m2/" | replace("^startup\\.m2$", "startup.m2.in", substring(5, file))
	else "packages/" | file)
    else return p#0;
    concatenate("https://github.com/Macaulay2/M2/blob/release-",
	version#"VERSION", "/M2/Macaulay2/", file,
	"#L", toString p#1, if #p >= 5 and p#3 != p#1 then ("-L", toString p#3)))

-- redefine show to display things in Jupyter

show Hypertext := show TEX := print

mimetypecmd = (
    if run "command -v xdg-mime > /dev/null" == 0
    then "!xdg-mime query filetype "
    else if run "command -v mimetype > /dev/null" == 0
    then "!mimetype -b "
    else if run "command -v file > /dev/null" == 0
    then "!file --mime -b "
    else "false ")

windowOpen = url -> LITERAL("<script>window.open(\"" | url |"\")</script>")

showURL = url -> (
    if match("^http", url) then windowOpen url
    else (
	file := (
	    if (m := regex("^file://(.*)", url)) =!= null
	    then substring(m#1, url)
	    else url);
	if not fileExists file then error(file, " does not exist");
	makeDirectory "show_files";
	copyFile(file, file = "show_files/" | baseFilename file);
	mimetype := first lines get(mimetypecmd | file);
	if match("^image", mimetype) then IMG("src" => file, "alt" => baseFilename file)
	else windowOpen("/files/" | file)))

show URL := url -> print showURL url#0

beginDocumentation()

TEST ///
-- source files in the Macaulay2 distribution link to GitHub
debug Core
url = "https://github.com/Macaulay2/M2/blob/release-" | version#"VERSION" |
    "/M2/Macaulay2/"
assert match("href=\"" | regexQuote url | "m2/matrix1\\.m2#L\\d+-L\\d+\"",
    html locate(ideal, Matrix))
assert match("^" | regexQuote url | "m2/startup\\.m2\\.in#L",
    toURL locate lines)
assert match("^" | regexQuote url | "packages/Saturation\\.m2#L",
    toURL locate(saturate, Ideal))
-- other source files are left alone
assert Equation(toURL new FilePosition from ("/tmp/foo.m2", 1, 2), "/tmp/foo.m2")
///

TEST ///
-- documentation links point to the website
debug Core
assert Equation(
    toURL "share/doc/Macaulay2/Macaulay2Doc/html/index.html",
    "https://www.macaulay2.com/doc/Macaulay2/share/doc/Macaulay2/Macaulay2Doc/html/index.html")
///

TEST ///
-- web URLs are opened in a new window
debug JupyterKernel
assert Equation(html showURL "https://www.macaulay2.com",
    "<script>window.open(\"https://www.macaulay2.com\")</script>")
-- missing files are an error
assert(try showURL "/nonexistent/foo.png" then false else true)
///

TEST ///
-- images have alt text, which is also their plain text output
debug JupyterKernel
makeDirectory(dir = temporaryFileName())
changeDirectory dir
file = temporaryFileName() | ".svg"
file << "<svg xmlns=\"http://www.w3.org/2000/svg\"/>" << close
assert Equation(net showURL file, baseFilename file)
///
