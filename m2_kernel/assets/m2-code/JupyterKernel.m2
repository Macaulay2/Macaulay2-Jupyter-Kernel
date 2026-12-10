newPackage("JupyterKernel", PackageImports => {"Text", "VectorGraphics"})

export {"changeJupyterMode", "jupyterHelp"}

importFrom(Core, {
	"htmlFilename",
	"InputPrompt",
	"InputContinuationPrompt",
	"isMissingDoc",
	"toURL"
	})

protect Jupyter

-- in case we try to reload this package:
path = append(path, currentFileDirectory)

jupyterMode = WebApp

jupyterPromptTag = "\x19"
ZZ#{Jupyter, InputPrompt} = n -> ZZ#{Standard, InputPrompt} n | jupyterPromptTag
-- should match continuation_prompt_regex passed to REPLWrapper
ZZ#{Jupyter, InputContinuationPrompt} = x -> "... : " | jupyterPromptTag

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
-- print x as it would be printed in the given mode
printAs = (mode, x) -> (
    if (f := lookup({mode, print}, class x)) =!= null
    then (
        f x;
        emitText net x)
    else << net x << endl;
    )
Thing#{Jupyter, print} = x -> printAs(jupyterMode, x)

-- added to Core in M2 1.26.05
if not Hypertext#?{TeXmacs, Print} then
    Hypertext#{TeXmacs, Print} = x -> << "\2html:" << html x << "\5"
-- print hypertext as HTML in texmacs mode too, as in webapp mode
Hypertext#{TeXmacs, print} = Hypertext#{TeXmacs, Print}

JupyterHidden = new Type of BasicList
JupyterHidden.AfterEval = x -> (lineNumber -= 1;)

changeJupyterMode = mode -> (
    jupyterMode = mode;
    new JupyterHidden)

-- help on a name for %help and the inspector, as its HTML between tags and
-- then its text, or nothing if it isn't documented
jupyterHelpTag = "\x1d"
jupyterHelp = s -> (
    if not isMissingDoc makeDocumentTag s then (
	h := help s;
	<< jupyterHelpTag << html h << jupyterHelpTag;
	emitText net h;
	<< flush);
    new JupyterHidden)

topLevelMode = Jupyter

-- help captures examples without stored output; keep our markup out of them
oldCapture = lookup(capture, String)
capture String := opts -> s -> (
    mode := topLevelMode;
    topLevelMode = Standard;
    ret := (oldCapture opts) s;
    topLevelMode = mode;
    ret)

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

-- VectorGraphics would write an SVG file without its CSS and scripts
show Hypertext := show TEX := show GraphicsObject := print

windowOpen = url -> DIV {
    LITERAL("<script>window.open(\"" | url |"\")</script>"), HREF url}

-- local files are sent by the kernel, which reads the file at this path
jupyterFileTag = "\x17" -- opens and closes the path

showURL = url -> (
    if match("^http", url) then windowOpen url
    else (
	file := (
	    if (m := regex("^file://(.*)", url)) =!= null
	    then substring(m#1, url)
	    else url);
	if not fileExists file then error(file, " does not exist");
	concatenate(jupyterFileTag, realpath file, jupyterFileTag)))

show URL := url -> (
    x := showURL url#0;
    if instance(x, String) then (<< x << flush;)
    -- as HTML in standard mode too, like viewHelp
    else printAs(if jupyterMode === Standard then WebApp else jupyterMode, x))

-- viewHelp is help, but rendered as HTML in standard mode too, rather than
-- opening local files that the browser may not be able to reach
viewHelp#0 String :=
viewHelp#0 DocumentTag :=
viewHelp#0 Thing := x -> (
    if jupyterMode === Standard then printAs(WebApp, help x) else help x)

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
-- unless patched, startup.m2.in is wherever M2 was built
assert Equation(toURL new FilePosition from (
	"/build/M2/M2/Macaulay2/m2/startup.m2.in", 5, 1, 7, 2),
    url | "m2/startup.m2.in#L5-L7")
-- positions on one line or without an end get no end line
debug JupyterKernel
file = packagesDirectory | "Foo.m2"
assert Equation(toURL new FilePosition from (file, 3, 1, 3, 5),
    url | "packages/Foo.m2#L3")
assert Equation(toURL new FilePosition from (file, 3, 1),
    url | "packages/Foo.m2#L3")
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
-- links in help to other documentation pages point to the website
assert match(regexQuote(
	"href=\"https://www.macaulay2.com/doc/Macaulay2/share/doc/Macaulay2/Macaulay2Doc/html/_ideal.html\""),
    html help "ideal")
///

TEST ///
-- web URLs are opened in a new window, with a link in case they aren't
debug JupyterKernel
x = showURL "https://www.macaulay2.com"
assert match(regexQuote "<script>window.open(\"https://www.macaulay2.com\")</script>",
    html x)
assert match(regexQuote "<a href=\"https://www.macaulay2.com\">", html x)
assert Equation(toString net x, "https://www.macaulay2.com")
-- missing files are an error
assert(try showURL "/nonexistent/foo.png" then false else true)
///

TEST ///
-- examples run by help are captured without the kernel's markup
debug JupyterKernel
(err, out) = capture("1 + 1", UserMode => false)
assert(topLevelMode === Jupyter)
assert not match("[\\x02\\x05\\x0e\\x11\\x12\\x16\\x1f]", out)
assert match("o1 = 2", out)
///

TEST ///
-- local files are tagged with their absolute path for the kernel to send
debug JupyterKernel
file = temporaryFileName() | ".svg"
file << "<svg xmlns=\"http://www.w3.org/2000/svg\"/>" << close
tagged = "\x17" | realpath file | "\x17"
assert Equation(showURL file, tagged)
assert Equation(showURL("file://" | file), tagged)
-- relative paths too
changeDirectory replace("[^/]*$", "", file)
assert Equation(showURL baseFilename file, tagged)
///
