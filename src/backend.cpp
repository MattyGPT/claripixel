#include "backend.h"
#include <QFileInfo>
#include <QFutureWatcher>
#include <QImageReader>
#include <QImageWriter>
#include <QSaveFile>
#include <QStandardPaths>
#include <QUuid>
#include <QtConcurrentRun>
#include <csignal>

namespace {
QString localFolder() {
    return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/claripixel";
}

QString writePhoto(const QString &source, const QString &target) {
    QFile input(source);
    QSaveFile output(target);
    output.setDirectWriteFallback(false);
    if (!input.open(QIODevice::ReadOnly)) return input.errorString();
    if (!output.open(QIODevice::WriteOnly)) return output.errorString();
    if (QFileInfo(target).suffix().compare("png", Qt::CaseInsensitive) != 0) {
        QImageReader reader(&input, "png");
        const QImage enhanced = reader.read();
        if (enhanced.isNull()) return reader.errorString();
        QImageWriter writer(&output, "jpeg");
        writer.setQuality(95);
        if (!writer.write(enhanced)) return writer.errorString();
        return output.commit() ? QString() : output.errorString();
    }
    char buffer[65536];
    while (true) {
        const qint64 size = input.read(buffer, sizeof buffer);
        if (size < 0) return input.errorString();
        if (size == 0) break;
        if (output.write(buffer, size) != size) return output.errorString();
    }
    return output.commit() ? QString() : output.errorString();
}
}

Backend::Backend(QObject *parent, const QString &worker) : QObject(parent), m_worker(worker) {
    if (m_worker.isEmpty() && m_temp.isValid()) {
        m_worker = m_temp.filePath("worker.py");
        QFile::copy(":/worker.py", m_worker);
    }
    connect(&m_picker, &FilePicker::openSelected, this, &Backend::openPhoto);
    connect(&m_picker, &FilePicker::saveSelected, this, &Backend::savePhoto);
    connect(&m_picker, &FilePicker::failed, this, &Backend::message);
    m_job.setUnixProcessParameters(QProcess::UnixProcessFlag::CreateNewSession);
    connect(&m_job, &QProcess::readyReadStandardOutput, this, [this] {
        while (m_job.canReadLine()) {
            const QString line = QString::fromUtf8(m_job.readLine()).trimmed();
            if (!line.isEmpty()) message(line.left(400));
        }
    });
    connect(&m_job, &QProcess::readyReadStandardError, this, [this] {
        m_errors = (m_errors + QString::fromUtf8(m_job.readAllStandardError())).right(3000);
    });
    connect(&m_job, &QProcess::finished, this, &Backend::finished);
    connect(&m_job, &QProcess::errorOccurred, this, [this](QProcess::ProcessError e) {
        if (e == QProcess::FailedToStart) {
            m_timeout.stop();
            m_busy = false;
            message(m_job.errorString());
        }
    });
    m_timeout.setSingleShot(true);
    connect(&m_timeout, &QTimer::timeout, this, [this] {
        stop();
        m_stopped = tr("The Space timed out. Try again.");
    });
}

Backend::~Backend() {
    if (m_job.state() != QProcess::NotRunning) {
        stop();
        m_job.waitForFinished(2000);
    }
}

QString Backend::filename() const { return m_original.fileName(); }

bool Backend::localReady() const {
    const QString base = localFolder();
    return QFileInfo::exists(base + "/q8-v1.ready") && QFileInfo::exists(base + "/runtime/bin/python")
        && QFileInfo::exists(base + "/model/Kandinsky-ImageSR-2.0-x1-Q8_0.gguf");
}

void Backend::message(const QString &text) { m_status = text; emit changed(); }
void Backend::choose() { if (!m_busy) m_picker.openPhoto(); }

void Backend::openPhoto(const QUrl &url) {
    if (m_busy) return;
    QImageReader reader(url.toLocalFile());
    const auto size = reader.size();
    const auto format = reader.format().toLower();
    if (!url.isLocalFile() || !size.isValid() ||
        (format != "jpeg" && format != "png" && format != "webp")) {
        message(tr("Choose a readable JPEG, PNG, or WebP photo."));
        return;
    }
    m_original = url;
    m_originalSize = reader.transformation().testFlag(QImageIOHandler::TransformationRotate90)
        ? size.transposed() : size;
    if (!m_result.isEmpty()) QFile::remove(m_result.toLocalFile());
    m_result = QUrl();
    m_resultSize = {};
    m_dirty = false;
    message({});
}

void Backend::setupLocal() { if (!m_busy) start("setup", {}); }

void Backend::enhance(bool local, int scale, int creativity) {
    if (m_busy || m_original.isEmpty() || (scale != 2 && scale != 4) || creativity < 0 || creativity > 8) return;
    if (local && !localReady()) { message(tr("Set up the local model first.")); return; }
    m_scale = scale;
    m_pending = m_temp.filePath(QUuid::createUuid().toString(QUuid::WithoutBraces) + ".png");
    start(local ? "local" : "cloud", {m_original.toLocalFile(), m_pending, QString::number(scale), QString::number(creativity)});
}

void Backend::start(const QString &mode, const QStringList &args) {
    if (!m_temp.isValid() || !QFileInfo::exists(m_worker)) {
        message(tr("Could not prepare the temporary workspace."));
        return;
    }
    m_mode = mode;
    m_errors.clear();
    m_stopped.clear();
    m_busy = true;
    message(tr("Starting…"));
    QStringList command{"-u", m_worker, mode};
    command += args;
    m_job.start(mode == "local" ? localFolder() + "/runtime/bin/python" : "/usr/bin/python3", command);
    if (mode == "cloud") m_timeout.start(20 * 60 * 1000);
}

void Backend::stop() {
    if (!canStop()) return;
    m_stopped = tr("Stopped.");
    if (const auto pid = m_job.processId(); pid > 0) ::kill(-pid, SIGKILL);
    m_job.kill();
}

void Backend::finished(int code, QProcess::ExitStatus exit) {
    m_timeout.stop();
    m_busy = false;
    if (!m_stopped.isEmpty() || code || exit != QProcess::NormalExit) {
        if (!m_pending.isEmpty()) QFile::remove(m_pending);
        // Dependencies can print warnings and progress before the worker's final error.
        const QString detail = m_errors.trimmed().section('\n', -1).left(650);
        message(!m_stopped.isEmpty() ? m_stopped : detail.isEmpty() ? tr("Processing failed. Try again.") : detail);
        return;
    }
    if (m_mode == "setup") { message(tr("The local model is ready.")); return; }
    QImageReader reader(m_pending, "PNG");
    const auto size = reader.size();
    if (!size.isValid() || !reader.canRead()) {
        QFile::remove(m_pending);
        message(tr("The model returned an unreadable image."));
        return;
    }
    if (!m_result.isEmpty()) QFile::remove(m_result.toLocalFile());
    m_result = QUrl::fromLocalFile(m_pending);
    m_pending.clear();
    m_resultSize = size;
    m_resultScale = m_scale;
    m_dirty = true;
    message(tr("Enhanced photo ready."));
}

void Backend::saveAs(const QString &extension) {
    if (m_busy || m_result.isEmpty()) return;
    if (extension != "png" && extension != "jpg") return;
    const QFileInfo src(m_original.toLocalFile());
    m_picker.savePhoto(QUrl::fromLocalFile(src.dir().filePath(
        src.completeBaseName() + QString("-imagesr-%1x.%2").arg(m_resultScale).arg(extension))));
}

void Backend::savePhoto(const QUrl &url) {
    if (m_busy || m_result.isEmpty()) return;
    const QFileInfo target(url.toLocalFile());
    const QString extension = target.suffix().toLower();
    if (!url.isLocalFile() || (extension != "png" && extension != "jpg" && extension != "jpeg")) {
        message(tr("Choose a filename ending in .png, .jpg, or .jpeg."));
        return;
    }
    if (target == QFileInfo(m_original.toLocalFile()) || (!target.canonicalFilePath().isEmpty() &&
        target.canonicalFilePath() == QFileInfo(m_original.toLocalFile()).canonicalFilePath())) {
        message(tr("Choose a different name to keep the original photo."));
        return;
    }
    m_busy = m_saving = true;
    message(tr("Saving…"));
    auto *watcher = new QFutureWatcher<QString>(this);
    connect(watcher, &QFutureWatcher<QString>::finished, this, [this, watcher, target] {
        const QString error = watcher->result();
        watcher->deleteLater();
        m_busy = m_saving = false;
        if (error.isEmpty()) m_dirty = false;
        message(error.isEmpty() ? tr("Saved %1").arg(target.filePath()) : error);
    });
    watcher->setFuture(QtConcurrent::run(writePhoto, m_result.toLocalFile(), target.filePath()));
}
