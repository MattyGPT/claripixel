#pragma once
#include "portalfilepicker.h"
#include <QProcess>
#include <QSize>
#include <QTemporaryDir>
#include <QTimer>

class Backend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QUrl original READ original NOTIFY changed)
    Q_PROPERTY(QUrl result READ result NOTIFY changed)
    Q_PROPERTY(QSize originalSize READ originalSize NOTIFY changed)
    Q_PROPERTY(QSize resultSize READ resultSize NOTIFY changed)
    Q_PROPERTY(QString filename READ filename NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool canStop READ canStop NOTIFY changed)
    Q_PROPERTY(bool dirty READ dirty NOTIFY changed)
    Q_PROPERTY(bool localReady READ localReady NOTIFY changed)
public:
    explicit Backend(QObject *parent = nullptr, const QString &worker = {});
    ~Backend() override;
    QUrl original() const { return m_original; }
    QUrl result() const { return m_result; }
    QSize originalSize() const { return m_originalSize; }
    QSize resultSize() const { return m_resultSize; }
    QString filename() const;
    QString status() const { return m_status; }
    bool busy() const { return m_busy; }
    bool canStop() const { return m_busy && !m_saving; }
    bool dirty() const { return m_dirty; }
    bool localReady() const;
    Q_INVOKABLE void choose();
    Q_INVOKABLE void openPhoto(const QUrl &url);
    Q_INVOKABLE void enhance(bool local, int scale, int creativity);
    Q_INVOKABLE void setupLocal();
    Q_INVOKABLE void stop();
    Q_INVOKABLE void saveAs(const QString &extension = QStringLiteral("png"));
    void savePhoto(const QUrl &url);
signals:
    void changed();
private:
    void start(const QString &mode, const QStringList &args);
    void message(const QString &text);
    void finished(int code, QProcess::ExitStatus exit);
    QTemporaryDir m_temp;
    PortalFilePicker m_picker;
    QProcess m_job;
    QTimer m_timeout;
    QUrl m_original, m_result;
    QSize m_originalSize, m_resultSize;
    QString m_status, m_worker, m_mode, m_pending, m_errors, m_stopped;
    bool m_busy = false, m_saving = false, m_dirty = false;
    int m_scale = 2, m_resultScale = 2;
};
